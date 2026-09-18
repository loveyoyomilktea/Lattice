#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Bounded credential-free live TESTNET preloaded subscription receipt."""
from __future__ import annotations
from datetime import timedelta
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "target/release")]
from nautilus_trader.adapters.binance import BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment, BinanceProductType
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import BookType, InstrumentId, TraderId
from nautilus_trader.trading import Strategy
from scripts.subscription_control import PreloadedSubscriptionRegistry
from scripts.runtime_universe import RuntimeUniverse

SYMBOLS = ("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-L105-RECEIPT-001")

class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids", "duration_secs")
    def __new__(cls, *args, **kwargs):
        for key in cls._CUSTOM_FIELDS: kwargs.pop(key, None)
        return super().__new__(cls, *args, **kwargs)
    def __init__(self, instrument_ids, duration_secs=20, **_kwargs):
        super().__init__(); self.instrument_ids = instrument_ids; self.duration_secs = duration_secs

class LiveSubscriptionStrategy(Strategy):
    def __new__(cls, config, registry): return super().__new__(cls, config)
    def __init__(self, config, registry):
        super().__init__(config); self.registry = registry; self.runtime = RuntimeUniverse({key: {"tick_size": 0.01} for key in SYMBOLS}, SYMBOLS); self.pending_resubscribe = False; self.command_log = []
        self.ids = tuple(InstrumentId.from_str(value) for value in config.instrument_ids)
        self.events = {str(item): 0 for item in self.ids}; self.subscribe_calls = 0; self.unsubscribe_calls = 0; self.resubscribe_calls = 0; self.errors = []; self.orders_submitted = 0
    def on_start(self):
        for instrument in self.ids:
            self.subscribe_calls += 1; self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)
            if self.registry.subscribe(str(instrument)) != (True, "subscribed"): self.errors.append(f"registry subscribe {instrument}")
        self.clock.set_timer(name="l103_stop", interval=timedelta(seconds=self.config.duration_secs), callback=self._stop, fire_immediately=False)
        self.clock.set_timer(name="l105_resubscribe", interval=timedelta(seconds=1), callback=self._resubscribe_if_ready, fire_immediately=False)
    def _stop(self, _event=None): self.shutdown_system("bounded L103 live receipt complete")
    def _resubscribe_if_ready(self, _event=None):
        if self.pending_resubscribe and not self.registry.is_subscribed(SYMBOLS[0]):
            btc = InstrumentId.from_str(SYMBOLS[0]); self.subscribe_calls += 1; self.subscribe_book_deltas(btc, BookType.L2_MBP, managed=True)
            registry_result = self.registry.subscribe(SYMBOLS[0]); self.command_log.append({"operation": "resubscribe", "registry": registry_result})
            if registry_result != (True, "subscribed"): self.errors.append(f"registry resubscribe: {registry_result}")
            else: self.resubscribe_calls += 1
            self.pending_resubscribe = False
    def on_book_deltas(self, deltas):
        key = str(deltas.instrument_id); self.events[key] = self.events.get(key, 0) + 1
        if self.events[key] == 1:
            result = self.runtime.reconcile(key, owned_open_orders=0, nonzero_positions=0)
            if result != (True, "terminal_clean"): self.errors.append(f"reconcile {key}: {result}")
        try:
            if key == SYMBOLS[0] and self.events[key] == 1:
                self.unsubscribe_calls += 1; self.unsubscribe_book_deltas(deltas.instrument_id)
                registry_result = self.registry.unsubscribe(key); self.command_log.append({"operation": "unsubscribe", "registry": registry_result})
                if registry_result != (True, "unsubscribed"): self.errors.append(f"registry unsubscribe: {registry_result}")
                else: self.pending_resubscribe = True
            elif key == SYMBOLS[1] and self.events[key] == 1:
                pass
        except Exception as error: self.errors.append(f"{type(error).__name__}:{error}")
    def submit_order(self, *args, **kwargs): self.orders_submitted += 1; raise AssertionError("live receipt attempted order")
    def on_stop(self):
        result = {"gate": "L105_diagnose_fix_preloaded_unsubscribe_resubscribe_ordering", "status": "PASS_TESTNET_RECEIPT_ONLY" if all(self.events.get(key, 0) > 0 for key in SYMBOLS) and self.subscribe_calls == 3 and self.unsubscribe_calls == 1 and self.resubscribe_calls == 1 and not self.pending_resubscribe and not self.errors and self.orders_submitted == 0 and all(self.registry.is_subscribed(key) for key in SYMBOLS) and all(self.runtime.state_for(key).reconciled for key in SYMBOLS) else "BLOCKED", "environment": "Binance Futures TESTNET public market data", "events": self.events, "runtime_reconciliation": {key: self.runtime.state_for(key).__dict__ for key in SYMBOLS}, "subscribe_calls": self.subscribe_calls, "unsubscribe_calls": self.unsubscribe_calls, "resubscribe_calls": self.resubscribe_calls, "command_log": self.command_log, "registry": self.registry.snapshot(), "errors": self.errors, "execution_client": False, "credentials_used": False, "orders_submitted": self.orders_submitted, "evidence_boundary": "NT LiveNode native BinanceDataClient public TESTNET preloaded L2; serialized unsubscribe/resubscribe control receipt only, no unpreloaded injection or execution"}
        print(result, flush=True)

def main():
    registry = PreloadedSubscriptionRegistry(SYMBOLS)
    node = (LiveNode.builder("LATTICE-L105-RECEIPT-001", TRADER_ID, Environment.SANDBOX).with_reconciliation(reconciliation=False).with_risk_engine_config(LiveRiskEngineConfig(bypass=True)).add_data_client(None, BinanceDataClientFactory(), BinanceDataClientConfig(product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET, instrument_refresh_interval_secs=5, instrument_status_poll_secs=5)).build())
    node.add_strategy(LiveSubscriptionStrategy(Config(instrument_ids=SYMBOLS, duration_secs=20), registry)); node.run(); return 0
if __name__ == "__main__": raise SystemExit(main())
