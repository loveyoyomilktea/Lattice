#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice deterministic local maker submit/accept/cancel lifecycle."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "target/release"))

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
from nautilus_trader.model import (
    AccountType,
    BookType,
    Currency,
    InstrumentId,
    Money,
    OmsType,
    OrderSide,
    Quantity,
    TimeInForce,
    TraderId,
)
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.trading import Strategy
import lattice_py

NT_DOC_TUTORIALS = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/docs/tutorials"
sys.path.insert(0, str(NT_DOC_TUTORIALS))
from orderbook_data import deltas_from_frame  # noqa: E402


class LifecycleConfig(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_id",)

    def __new__(cls, *args: object, **kwargs: object):
        kwargs.pop("instrument_id", None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_id: str, **_kwargs: object) -> None:
        super().__init__()
        self.instrument_id = instrument_id


class LocalMakerLifecycleStrategy(Strategy):
    def __init__(self, config: LifecycleConfig) -> None:
        super().__init__(config)
        self._instrument_id = InstrumentId.from_str(config.instrument_id)
        self._active_order = None
        self.book_delta_count = 0
        self.submit_requests = 0
        self.submitted = 0
        self.accepted = 0
        self.cancel_requested = False
        self.canceled = 0
        self.filled = 0
        self.rejected = 0
        self.post_only_seen = False
        self.reduce_only_seen = False
        self.nt_event_sequence: list[str] = []

    def on_start(self) -> None:
        self.subscribe_book_deltas(self._instrument_id, BookType.L2_MBP, managed=True)

    def on_book_deltas(self, deltas) -> None:
        self.book_delta_count += 1
        if (
            self._active_order is not None
            and self.accepted > 0
            and not self.cancel_requested
            and not self._active_order.is_closed
        ):
            self.cancel_requested = True
            self.nt_event_sequence.append("cancel_requested")
            self.cancel_order(self._active_order.client_order_id)
            return

        book = self.cache.order_book(deltas.instrument_id)
        if book is None or self._active_order is not None:
            return
        bid = book.best_bid_price()
        bid_size = book.best_bid_size()
        if bid is None or bid_size is None or bid_size <= 0:
            return

        order = self.order_factory.limit(
            instrument_id=self._instrument_id,
            order_side=OrderSide.BUY,
            quantity=Quantity.from_str("0.001000"),
            price=bid,
            time_in_force=TimeInForce.GTC,
            post_only=True,
        )
        self._active_order = order
        self.post_only_seen = bool(order.is_post_only)
        self.reduce_only_seen = bool(order.is_reduce_only)
        self.submit_requests += 1
        self.submit_order(order)

    def on_order_submitted(self, event) -> None:
        self.nt_event_sequence.append("submitted")
        self.submitted += 1

    def on_order_accepted(self, event) -> None:
        self.nt_event_sequence.append("accepted")
        self.accepted += 1

    def on_order_canceled(self, event) -> None:
        self.nt_event_sequence.append("canceled")
        self.canceled += 1

    def on_order_filled(self, event) -> None:
        self.filled += 1

    def on_order_rejected(self, event) -> None:
        self.rejected += 1

    def on_stop(self) -> None:
        self.cancel_all_orders(self._instrument_id)

def main() -> int:
    data_dir = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/test_data/binance"
    instrument = TestInstrumentProvider.btcusdt_binance()
    snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
    updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
    deltas = deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)

    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-LIFECYCLE-001")))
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
    strategy = LocalMakerLifecycleStrategy(LifecycleConfig(instrument_id=str(instrument.id)))
    engine.add_strategy(strategy)
    engine.run()

    result = {
        "phase": "L4 local deterministic maker lifecycle",
        "instrument": str(instrument.id),
        "book_deltas": strategy.book_delta_count,
        "submit_requests": strategy.submit_requests,
        "submitted": strategy.submitted,
        "accepted": strategy.accepted,
        "canceled": strategy.canceled,
        "filled": strategy.filled,
        "rejected": strategy.rejected,
        "post_only_seen": strategy.post_only_seen,
        "reduce_only_seen": strategy.reduce_only_seen,
        "nt_event_sequence": strategy.nt_event_sequence,
        "rust_replayed_state": lattice_py.replay_order_lifecycle("normal", strategy.nt_event_sequence),
        "status": "PASS"
        if strategy.book_delta_count > 0
        and strategy.submit_requests == 1
        and strategy.submitted == 1
        and strategy.accepted == 1
        and strategy.canceled == 1
        and strategy.filled == 0
        and strategy.rejected == 0
        and strategy.post_only_seen
        and not strategy.reduce_only_seen
        and lattice_py.replay_order_lifecycle("normal", strategy.nt_event_sequence) == "canceled"
        else "BLOCKED",
        "evidence_boundary": "Local NT rc4 BacktestEngine maker-only submit/accepted/cancel lifecycle; no live credentials, no Testnet, no fill or profitability claim.",
    }
    print(result)
    engine.dispose()
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
