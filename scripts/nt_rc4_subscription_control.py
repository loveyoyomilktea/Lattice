#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice NT rc4 preloaded-instrument subscription control receipt."""
from __future__ import annotations

from pathlib import Path
import sys

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
from nautilus_trader.model import AccountType, BookType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.trading import Strategy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/docs/tutorials"))
from orderbook_data import deltas_from_frame  # noqa: E402


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_id",)

    def __new__(cls, *args: object, **kwargs: object):
        kwargs.pop("instrument_id", None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_id: str, **_kwargs: object) -> None:
        super().__init__()
        self.instrument_id = instrument_id


class SubscriptionStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.instrument_id = InstrumentId.from_str(config.instrument_id)
        self.book_deltas = 0
        self.subscribe_calls = 0
        self.unsubscribe_calls = 0
        self.control_errors: list[str] = []
        self.resubscribed = False
        self.orders_submitted = 0

    def on_start(self) -> None:
        self.subscribe_calls += 1
        self.subscribe_book_deltas(self.instrument_id, BookType.L2_MBP, managed=True)

    def on_book_deltas(self, _deltas) -> None:
        self.book_deltas += 1
        if self.book_deltas == 1:
            try:
                self.unsubscribe_calls += 1
                self.unsubscribe_book_deltas(self.instrument_id)
            except Exception as error:
                self.control_errors.append(f"unsubscribe:{type(error).__name__}:{error}")
        elif self.book_deltas == 2 and not self.resubscribed:
            try:
                self.resubscribed = True
                self.subscribe_calls += 1
                self.subscribe_book_deltas(self.instrument_id, BookType.L2_MBP, managed=True)
            except Exception as error:
                self.control_errors.append(f"subscribe:{type(error).__name__}:{error}")


def main() -> int:
    data_dir = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/test_data/binance"
    instrument = TestInstrumentProvider.btcusdt_binance()
    snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
    updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
    deltas = deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)

    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-SUBS-001")))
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
    strategy = SubscriptionStrategy(Config(instrument_id=str(instrument.id)))
    engine.add_strategy(strategy)
    engine.run()
    result = {
        "phase": "L8 NT preloaded instrument subscription control",
        "instrument": str(instrument.id),
        "book_deltas": strategy.book_deltas,
        "subscribe_calls": strategy.subscribe_calls,
        "unsubscribe_calls": strategy.unsubscribe_calls,
        "resubscribed": strategy.resubscribed,
        "control_errors": strategy.control_errors,
        "execution_client": False,
        "orders_submitted": 0,
        "status": "PASS"
        if strategy.book_deltas > 0
        and strategy.subscribe_calls >= 1
        and strategy.unsubscribe_calls == 1
        and not strategy.control_errors
        and strategy.orders_submitted == 0
        else "BLOCKED",
        "evidence_boundary": "Control-plane subscription/unsubscription receipt for one preloaded NT rc4 instrument only; not proof of multi-instrument live hot add/remove or unpreloaded provider injection.",
    }
    print(result)
    engine.dispose()
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
