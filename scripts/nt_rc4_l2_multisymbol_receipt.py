#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Credential-free NT rc4 multi-instrument L2 receipt.

The BTC depth fixture is reused only to exercise independent InstrumentId routing;
it is not evidence of ETH/SOL venue data quality or production universe coverage.
No execution client and no order submission.
"""
from __future__ import annotations

from dataclasses import dataclass, field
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

DOC_TUTORIALS = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/docs/tutorials"
sys.path.insert(0, str(DOC_TUTORIALS))
from orderbook_data import deltas_from_frame  # noqa: E402

SYMBOLS = ("BTCUSDT", "ETHUSDT")


class MultiReceiptConfig(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids",)

    def __new__(cls, *args: object, **kwargs: object):
        kwargs.pop("instrument_ids", None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_ids: tuple[str, ...], **_kwargs: object) -> None:
        super().__init__()
        self.instrument_ids = instrument_ids


@dataclass
class State:
    instrument: InstrumentId
    book_deltas: int = 0
    snapshot_seen: bool = False
    native_ready: bool = False
    crossed: int = 0
    signals: int = 0
    signal_errors: int = 0
    quotes: int = 0
    quote_errors: int = 0
    quantized: int = 0
    non_passive: int = 0
    admissions: int = 0
    admission_rejections: int = 0
    last_sequence: int | None = None
    previous_levels: list[tuple[float, float, float, float]] | None = None
    mids: list[float] = field(default_factory=list)
    last_error: str | None = None
    first_mid: float | None = None


class MultiL2ReceiptStrategy(Strategy):
    def __init__(self, config: MultiReceiptConfig) -> None:
        super().__init__(config)
        self.states = {InstrumentId.from_str(value): State(InstrumentId.from_str(value)) for value in config.instrument_ids}
        self.orders_submitted = 0

    def on_start(self) -> None:
        for instrument in self.states:
            self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)

    def on_book_deltas(self, deltas) -> None:
        state = self.states[deltas.instrument_id]
        state.book_deltas += 1
        state.last_sequence = int(deltas.sequence)
        state.snapshot_seen = state.snapshot_seen or bool(int(deltas.flags) & 32)
        book = self.cache.order_book(deltas.instrument_id)
        if book is None:
            return
        bids, asks = tuple(book.bids()), tuple(book.asks())
        if not bids or not asks:
            return
        bid_px, ask_px = float(bids[0].price), float(asks[0].price)
        if bid_px >= ask_px:
            state.crossed += 1
            return
        state.native_ready = True
        levels = [(float(b.price), float(b.size()), float(a.price), float(a.size())) for b, a in zip(bids, asks)]
        state.mids = (state.mids + [(bid_px + ask_px) / 2.0])[-32:]
        if state.first_mid is None:
            state.first_mid = (bid_px + ask_px) / 2.0
        state.last_error = None
        try:
            signal = lattice_py.build_signal_snapshot(
                levels, state.last_sequence, int(deltas.ts_event), state.mids,
                int(deltas.ts_event), 0, state.previous_levels,
                None, None, None, None, None,
            )
            state.signals += 1
            state.previous_levels = levels
            bid_size, ask_size = float(bids[0].size()), float(asks[0].size())
            micro = (bid_px * ask_size + ask_px * bid_size) / (bid_size + ask_size)
            quote = lattice_py.compute_quote_plan_with_signals(
                str(deltas.instrument_id), bid_px, ask_px, bid_size, ask_size,
                micro, signal["obi"], state.last_sequence, 0.0, (bid_px + ask_px) / 2.0,
                1.0, 1.0, 1_000.0, 0.001, 0.1, 0.0002, 0.01, 0.001,
                0.2, 0.0, 0.0, 0.0,
            )
            if quote["source_sequence"] != state.last_sequence:
                raise RuntimeError("sequence mismatch")
            tick = 0.01
            if abs(quote["bid_price"] / tick - round(quote["bid_price"] / tick)) > 1e-8 or abs(
                quote["ask_price"] / tick - round(quote["ask_price"] / tick)
            ) > 1e-8:
                raise RuntimeError("not quantized")
            if quote["bid_price"] >= ask_px or quote["ask_price"] <= bid_px or quote["bid_price"] >= quote["ask_price"]:
                state.non_passive += 1
                raise RuntimeError("not passive")
            state.quantized += 1
            state.quotes += 1
            admission = lattice_py.admit_quote(
                str(deltas.instrument_id), (bid_px + ask_px) / 2.0, 0.001,
                True, False, 0.0, 0.0, 0.0, (bid_px + ask_px) / 2.0,
                1_000.0, 1_000.0, 8.0, 2.0, 1.0, 3.0,
            )
            if admission == "allowed":
                state.admissions += 1
            else:
                state.admission_rejections += 1
        except Exception as error:
            state.last_error = f"{type(error).__name__}: {error}"
            if state.signals > state.quotes:
                state.quote_errors += 1
            else:
                state.signal_errors += 1

    def submit_order(self, *args, **kwargs):
        self.orders_submitted += 1
        raise AssertionError("multi-instrument receipt-only attempted order submission")


def instrument_for(symbol: str):
    return {
        "BTCUSDT": TestInstrumentProvider.btcusdt_binance,
        "ETHUSDT": TestInstrumentProvider.ethusdt_binance,
    }[symbol]()


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "vendor/nautilus-trader/test_data/binance"
    instruments = [instrument_for(symbol) for symbol in SYMBOLS]
    all_deltas = []
    fixture_scales = {"BTCUSDT": (1.0, 1.0), "ETHUSDT": (0.05, 0.5)}
    for symbol, instrument in zip(SYMBOLS, instruments):
        snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
        updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
        if symbol != "BTCUSDT":
            snapshot = snapshot.copy()
            updates = updates.copy()
            snapshot["instrument_id"] = str(instrument.id)
            updates["instrument_id"] = str(instrument.id)
        price_scale, size_scale = fixture_scales[symbol]
        if price_scale != 1.0 or size_scale != 1.0:
            for frame in (snapshot, updates):
                frame["price"] = (frame["price"] * price_scale).round(instrument.price_precision)
                frame["size"] = (frame["size"] * size_scale).round(instrument.size_precision)
        all_deltas.extend(deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument))
    all_deltas.sort(key=lambda item: (item.ts_init, str(item.instrument_id)))
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-MULTI-RECEIPT-001")))
    engine.add_venue(
        venue=BINANCE_VENUE, oms_type=OmsType.NETTING, account_type=AccountType.CASH,
        base_currency=None, starting_balances=[Money(1_000_000, Currency.from_str("USDT"))],
        book_type=BookType.L2_MBP,
    )
    for instrument in instruments:
        engine.add_instrument(instrument)
    engine.add_data(all_deltas)
    strategy = MultiL2ReceiptStrategy(
        MultiReceiptConfig(instrument_ids=tuple(str(i.id) for i in instruments))
    )
    engine.add_strategy(strategy)
    engine.run()
    per_instrument = {}
    for instrument, state in strategy.states.items():
        per_instrument[str(instrument)] = {
            "book_deltas": state.book_deltas, "snapshot_seen": state.snapshot_seen,
            "native_ready": state.native_ready, "crossed": state.crossed,
            "signal_updates": state.signals, "signal_errors": state.signal_errors,
            "quote_updates": state.quotes, "quote_errors": state.quote_errors,
            "quantized_updates": state.quantized, "non_passive": state.non_passive,
            "admission_updates": state.admissions, "admission_rejections": state.admission_rejections,
            "last_sequence": state.last_sequence, "last_error": state.last_error,
            "first_mid": state.first_mid,
        }
    passed = all(
        value["book_deltas"] > 0 and value["native_ready"] and value["crossed"] == 0
        and value["signal_updates"] > 0 and value["signal_errors"] == 0
        and value["quote_updates"] > 0 and value["quantized_updates"] > 0
        and value["non_passive"] == 0 and value["admission_updates"] > 0
        and value["admission_rejections"] == 0
        for value in per_instrument.values()
    ) and len({value["first_mid"] for value in per_instrument.values()}) == len(per_instrument) and strategy.orders_submitted == 0
    result = {
        "phase": "L16 NT rc4 multi-instrument native L2 receipt-only",
        "project": str(root), "symbols": list(SYMBOLS),
        "fixture_source": "BTC depth CSV transformed with per-instrument price/size scales; synthetic routing fixture only",
        "per_instrument": per_instrument, "orders_submitted": strategy.orders_submitted,
        "execution_client": False, "status": "PASS_MULTI_INSTRUMENT_RECEIPT_ONLY" if passed else "BLOCKED",
        "evidence_boundary": "NT rc4 multi-InstrumentId native L2 routing with independent per-instrument state; fixture reuse is not venue-data or final-universe evidence.",
    }
    print(result)
    engine.dispose()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
