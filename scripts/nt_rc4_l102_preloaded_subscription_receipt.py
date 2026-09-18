#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""L102 adapter-safe preloaded multi-instrument subscription receipt."""
from __future__ import annotations
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "target/release"), str(ROOT / "vendor/nautilus-trader/docs/tutorials")]
from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
from nautilus_trader.model import AccountType, BookType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.trading import Strategy
from orderbook_data import deltas_from_frame
from scripts.subscription_control import PreloadedSubscriptionRegistry

SYMBOLS = ("BTCUSDT", "ETHUSDT")

class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids",)
    def __new__(cls, *args, **kwargs):
        kwargs.pop("instrument_ids", None); return super().__new__(cls, *args, **kwargs)
    def __init__(self, instrument_ids, **_kwargs): super().__init__(); self.instrument_ids = instrument_ids

class MultiSubscriptionStrategy(Strategy):
    def __new__(cls, config, registry): return super().__new__(cls, config)
    def __init__(self, config, registry):
        super().__init__(config); self.registry = registry
        self.ids = tuple(InstrumentId.from_str(value) for value in config.instrument_ids)
        self.events = {str(item): 0 for item in self.ids}; self.subscribe_calls = 0; self.unsubscribe_calls = 0; self.resubscribe_calls = 0; self.errors = []; self.orders_submitted = 0
    def on_start(self):
        for instrument in self.ids:
            self.subscribe_calls += 1; self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)
            result = self.registry.subscribe(str(instrument));
            if result != (True, "subscribed"): self.errors.append(f"registry subscribe {instrument}: {result}")
    def on_book_deltas(self, deltas):
        key = str(deltas.instrument_id); self.events[key] += 1
        if key == "BTCUSDT.BINANCE" and self.events[key] == 1:
            self.unsubscribe_calls += 1; self.unsubscribe_book_deltas(deltas.instrument_id)
            if self.registry.unsubscribe(key) != (True, "unsubscribed"): self.errors.append("registry unsubscribe BTC")
        if key == "ETHUSDT.BINANCE" and self.events[key] == 1:
            btc = InstrumentId.from_str("BTCUSDT.BINANCE"); self.resubscribe_calls += 1; self.subscribe_calls += 1; self.subscribe_book_deltas(btc, BookType.L2_MBP, managed=True)
            if self.registry.subscribe("BTCUSDT.BINANCE") != (True, "subscribed"): self.errors.append("registry resubscribe BTC")
    def submit_order(self, *args, **kwargs): self.orders_submitted += 1; raise AssertionError("receipt-only submitted order")

def main():
    instruments = [TestInstrumentProvider.btcusdt_binance(), TestInstrumentProvider.ethusdt_binance()]; data_dir = ROOT / "vendor/nautilus-trader/test_data/binance"; data = []
    for symbol, instrument, scale in [("BTCUSDT", instruments[0], (1.0, 1.0)), ("ETHUSDT", instruments[1], (0.05, 0.5))]:
        for name in ("btcusdt-depth-snap.csv", "btcusdt-depth-update.csv"):
            frame = load_binance_order_book_deltas(data_dir / name).copy(); frame["instrument_id"] = str(instrument.id); frame["price"] = (frame["price"] * scale[0]).round(instrument.price_precision); frame["size"] = (frame["size"] * scale[1]).round(instrument.size_precision); data.extend(deltas_from_frame(frame, instrument))
    data.sort(key=lambda item: (item.ts_init, str(item.instrument_id)))
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-L102-RECEIPT-001"))); engine.add_venue(venue=BINANCE_VENUE, oms_type=OmsType.NETTING, account_type=AccountType.CASH, base_currency=None, starting_balances=[Money(1_000_000, Currency.from_str("USDT"))], book_type=BookType.L2_MBP)
    for instrument in instruments: engine.add_instrument(instrument)
    engine.add_data(data); registry = PreloadedSubscriptionRegistry(tuple(str(item.id) for item in instruments)); strategy = MultiSubscriptionStrategy(Config(instrument_ids=tuple(str(item.id) for item in instruments)), registry); engine.add_strategy(strategy); engine.run()
    passed = all(value > 1 for value in strategy.events.values()) and strategy.subscribe_calls == 3 and strategy.unsubscribe_calls == 1 and strategy.resubscribe_calls == 1 and not strategy.errors and strategy.orders_submitted == 0 and all(registry.is_subscribed(key) for key in registry.instruments)
    result = {"gate": "L102_adapter_safe_preloaded_multisymbol_subscription_lifecycle_receipt", "status": "PASS_RECEIPT_ONLY" if passed else "BLOCKED", "events": strategy.events, "subscribe_calls": strategy.subscribe_calls, "unsubscribe_calls": strategy.unsubscribe_calls, "resubscribe_calls": strategy.resubscribe_calls, "registry": registry.snapshot(), "errors": strategy.errors, "execution_client": False, "orders_submitted": strategy.orders_submitted, "evidence_boundary": "NT rc4 preloaded multi-instrument subscription lifecycle only; no unpreloaded injection, venue execution, or production evidence"}; print(result); engine.dispose(); return 0 if passed else 1
if __name__ == "__main__": raise SystemExit(main())
