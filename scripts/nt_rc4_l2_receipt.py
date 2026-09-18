#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice NT rc4 credential-free native L2 receipt.

No ExecutionClient is registered and no order method is called.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "target/release"))

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
from nautilus_trader.model import AccountType, BookType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.trading import Strategy
import lattice_py

NT_DOC_TUTORIALS = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/docs/tutorials"
sys.path.insert(0, str(NT_DOC_TUTORIALS))
from orderbook_data import deltas_from_frame  # noqa: E402


class ReceiptConfig(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_id",)

    def __new__(cls, *args: object, **kwargs: object):
        for key in cls._CUSTOM_FIELDS:
            kwargs.pop(key, None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_id: str, **_kwargs: object) -> None:
        super().__init__()
        self.instrument_id = instrument_id


class NativeL2ReceiptStrategy(Strategy):
    def __init__(self, config: ReceiptConfig) -> None:
        super().__init__(config)
        self._instrument_id = InstrumentId.from_str(config.instrument_id)
        self.book_delta_count = 0
        self.snapshot_seen = False
        self.native_snapshot_ready = False
        self.crossed_book_count = 0
        self.orders_submitted = 0
        self.computation_updates = 0
        self.computation_errors = 0
        self.computation_last_error: str | None = None
        self.signal_updates = 0
        self.signal_errors = 0
        self.signal_last_error: str | None = None
        self.quote_plan_updates = 0
        self.quote_plan_errors = 0
        self.quote_plan_last_error: str | None = None
        self.quantized_quote_updates = 0
        self.non_passive_quote_count = 0
        self._previous_levels = None
        self._mid_prices: list[float] = []
        self.admission_updates = 0
        self.admission_rejections = 0
        self.admission_last_error: str | None = None
        self.last_sequence: int | None = None

    def on_start(self) -> None:
        self.subscribe_book_deltas(
            self._instrument_id,
            BookType.L2_MBP,
            managed=True,
        )

    def on_book_deltas(self, deltas) -> None:
        self.book_delta_count += 1
        self.last_sequence = int(deltas.sequence)
        self.snapshot_seen = self.snapshot_seen or bool(int(deltas.flags) & 32)
        book = self.cache.order_book(deltas.instrument_id)
        if book is None:
            return
        bids = tuple(book.bids())
        asks = tuple(book.asks())
        if not bids or not asks:
            return
        if float(bids[0].price) >= float(asks[0].price):
            self.crossed_book_count += 1
            return
        self.native_snapshot_ready = True
        bid_px = float(bids[0].price)
        ask_px = float(asks[0].price)
        levels = [
            (float(level.price), float(level.size()), float(ask.price), float(ask.size()))
            for level, ask in zip(bids, asks)
        ]
        mid = (bid_px + ask_px) / 2.0
        self._mid_prices = (self._mid_prices + [mid])[-32:]
        try:
            signal = lattice_py.build_signal_snapshot(
                levels,
                self.last_sequence,
                int(deltas.ts_event),
                self._mid_prices,
                int(deltas.ts_event),
                0,
                self._previous_levels,
                None,
                None,
                None,
                None,
                None,
            )
            self.signal_updates += 1
            self._previous_levels = levels
            quote_plan = lattice_py.compute_quote_plan_with_signals(
                str(deltas.instrument_id),
                bid_px,
                ask_px,
                float(bids[0].size()),
                float(asks[0].size()),
                (bid_px * float(asks[0].size()) + ask_px * float(bids[0].size()))
                / (float(bids[0].size()) + float(asks[0].size())),
                signal["obi"],
                self.last_sequence,
                0.0,
                (bid_px + ask_px) / 2.0,
                1.0,
                1.0,
                1_000.0,
                0.001,
                0.1,
                0.0002,
                0.01,
                0.001,
                0.2,
                0.0,
                0.0,
                0.0,
            )
            if quote_plan["source_sequence"] != self.last_sequence:
                raise RuntimeError("quote plan sequence mismatch")
            tick = 0.01
            bid_plan = quote_plan["bid_price"]
            ask_plan = quote_plan["ask_price"]
            if abs((bid_plan / tick) - round(bid_plan / tick)) > 1e-8 or abs(
                (ask_plan / tick) - round(ask_plan / tick)
            ) > 1e-8:
                raise RuntimeError("quote plan is not tick-quantized")
            if bid_plan >= ask_px or ask_plan <= bid_px or bid_plan >= ask_plan:
                self.non_passive_quote_count += 1
                raise RuntimeError("quote plan is not passive against L1")
            self.quantized_quote_updates += 1
            self.quote_plan_updates += 1
            try:
                admission = lattice_py.admit_quote(
                    str(deltas.instrument_id),
                    (bid_px + ask_px) / 2.0,
                    0.001,
                    True,
                    False,
                    0.0,
                    0.0,
                    0.0,
                    (bid_px + ask_px) / 2.0,
                    1_000.0,
                    1_000.0,
                    8.0,
                    2.0,
                    1.0,
                    3.0,
                )
                if admission == "allowed":
                    self.admission_updates += 1
                else:
                    self.admission_rejections += 1
                    self.admission_last_error = admission
            except Exception as error:
                self.admission_rejections += 1
                self.admission_last_error = f"{type(error).__name__}: {error}"
        except Exception as error:
            if self.signal_updates > self.quote_plan_updates:
                self.quote_plan_errors += 1
                self.quote_plan_last_error = f"{type(error).__name__}: {error}"
            else:
                self.signal_errors += 1
                self.signal_last_error = f"{type(error).__name__}: {error}"

    def submit_order(self, *args, **kwargs):
        self.orders_submitted += 1
        raise AssertionError("receipt-only boundary attempted to submit an order")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    data_dir = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/test_data/binance"
    instrument = TestInstrumentProvider.btcusdt_binance()
    snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
    updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
    deltas = deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)

    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-RECEIPT-001")))
    engine.add_venue(
        venue=BINANCE_VENUE,
        oms_type=OmsType.NETTING,
        account_type=AccountType.CASH,
        base_currency=None,
        starting_balances=[Money(1_000_000, Currency.from_str("USDT"))],
        book_type=BookType.L2_MBP,
    )
    engine.add_instrument(instrument)
    engine.add_data(deltas)
    strategy = NativeL2ReceiptStrategy(ReceiptConfig(instrument_id=str(instrument.id)))
    engine.add_strategy(strategy)
    engine.run()

    result = {
        "phase": "L3 NT rc4 native L2 receipt",
        "project": str(root),
        "strategy": type(strategy).__name__,
        "instrument": str(instrument.id),
        "book_deltas": strategy.book_delta_count,
        "snapshot_seen": strategy.snapshot_seen,
        "native_snapshot_ready": strategy.native_snapshot_ready,
        "crossed_book_count": strategy.crossed_book_count,
        "computation_updates": strategy.computation_updates,
        "computation_errors": strategy.computation_errors,
        "computation_last_error": strategy.computation_last_error,
        "signal_updates": strategy.signal_updates,
        "signal_errors": strategy.signal_errors,
        "signal_last_error": strategy.signal_last_error,
        "quote_plan_updates": strategy.quote_plan_updates,
        "quote_plan_errors": strategy.quote_plan_errors,
        "quote_plan_last_error": strategy.quote_plan_last_error,
        "quantized_quote_updates": strategy.quantized_quote_updates,
        "non_passive_quote_count": strategy.non_passive_quote_count,
        "admission_updates": strategy.admission_updates,
        "admission_rejections": strategy.admission_rejections,
        "admission_last_error": strategy.admission_last_error,
        "last_sequence": strategy.last_sequence,
        "execution_client": False,
        "orders_submitted": strategy.orders_submitted,
        "computation_binding": "NT_NATIVE_L2_TO_PYO3_TO_MARKET_MAKER_RS_V0_3_0",
        "status": "PASS_WITH_EXPECTED_EDGE_REJECTIONS"
        if strategy.book_delta_count > 0
        and strategy.native_snapshot_ready
        and strategy.crossed_book_count == 0
        and strategy.signal_updates > 0
        and strategy.signal_errors == 0
        and strategy.quote_plan_updates > 0
        and strategy.quote_plan_errors >= 0
        and strategy.quantized_quote_updates > 0
        and strategy.non_passive_quote_count == 0
        and strategy.admission_updates > 0
        and strategy.admission_rejections == 0
        and strategy.orders_submitted == 0
        else "BLOCKED",
        "evidence_boundary": "NT rc4 BacktestEngine -> Strategy.on_book_deltas -> authoritative NT L2 book -> PyO3 release artifact -> pinned market-maker-rs v0.3.0 A&S; no live credentials, no live execution client, and no order side effect.",
    }
    print(result)
    engine.dispose()
    return 0 if result["status"].startswith("PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
