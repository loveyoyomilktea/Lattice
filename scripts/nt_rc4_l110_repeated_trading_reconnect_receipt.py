#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Bounded credential-free TESTNET trading-stream reconnect capability receipt."""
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
from nautilus_trader.model import BookType, ClientId, InstrumentId, TraderId
from nautilus_trader.trading import Strategy
from scripts.subscription_control import PreloadedSubscriptionRegistry
from scripts.runtime_universe import RuntimeUniverse

SYMBOLS = ("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-L110-RECEIPT-001")

class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids", "duration_secs")
    def __new__(cls, *args, **kwargs):
        for key in cls._CUSTOM_FIELDS: kwargs.pop(key, None)
        return super().__new__(cls, *args, **kwargs)
    def __init__(self, instrument_ids, duration_secs=45, **_kwargs):
        super().__init__(); self.instrument_ids = instrument_ids; self.duration_secs = duration_secs

class TradingReconnectStrategy(Strategy):
    def __new__(cls, config, registry): return super().__new__(cls, config)
    def __init__(self, config, registry):
        super().__init__(config); self.registry = registry
        self.runtime = RuntimeUniverse({key: {"tick_size": 0.01} for key in SYMBOLS}, SYMBOLS)
        self.ids = tuple(InstrumentId.from_str(value) for value in config.instrument_ids)
        self.events = {str(item): 0 for item in self.ids}; self.reconnect_requests = 0
        self.reconnect_log = []; self.errors = []; self.orders_submitted = 0
    def on_start(self):
        for instrument in self.ids:
            self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)
            if self.registry.subscribe(str(instrument)) != (True, "subscribed"):
                self.errors.append(f"registry subscribe {instrument}")
        self.clock.set_timer(name="l110_stop", interval=timedelta(seconds=self.config.duration_secs), callback=self._stop, fire_immediately=False)
    def _stop(self, _event=None): self.shutdown_system("bounded L110 trading reconnect receipt complete")
    def on_book_deltas(self, deltas):
        key = str(deltas.instrument_id); self.events[key] = self.events.get(key, 0) + 1
        if self.events[key] == 1:
            result = self.runtime.reconcile(key, owned_open_orders=0, nonzero_positions=0)
            if result != (True, "terminal_clean"): self.errors.append(f"reconcile {key}: {result}")
        if key == SYMBOLS[0] and self.reconnect_requests < 3 and self.events[key] in (20, 200, 300):
            try:
                self.reconnect_socket(ClientId.from_str("BINANCE"), "binance-futures-trading")
                self.reconnect_requests += 1
                self.reconnect_log.append({"endpoint": "binance-futures-trading", "request_index": self.reconnect_requests, "trigger_instrument": key, "trigger_events": self.events[key], "accepted": True})
            except Exception as error:
                self.errors.append({"type": type(error).__name__, "text": str(error), "trigger_events": self.events[key]})
    def submit_order(self, *args, **kwargs): self.orders_submitted += 1; raise AssertionError("receipt attempted order")
    def on_stop(self):
        result = {"gate": "L110_testnet_repeated_trading_stream_reconnect_receipt_only", "status": "PASS_TESTNET_RECEIPT_ONLY" if all(self.events.get(key, 0) > 0 for key in SYMBOLS) and self.reconnect_requests == 3 and not self.errors and self.orders_submitted == 0 and all(self.runtime.state_for(key).reconciled for key in SYMBOLS) else "PARTIAL_OR_BLOCKED", "environment": "Binance Futures TESTNET public market data; trading reconnect capability request without execution client", "events": self.events, "reconnect_log": self.reconnect_log, "reconnect_requests": self.reconnect_requests, "runtime_reconciliation": {key: self.runtime.state_for(key).__dict__ for key in SYMBOLS}, "registry": self.registry.snapshot(), "errors": self.errors, "execution_client": False, "credentials_used": False, "orders_submitted": self.orders_submitted, "evidence_boundary": "Credential-free native NT LiveNode BinanceDataClient receipt; endpoint request is capability/control-plane evidence only, not active account recovery or execution evidence"}
        print(result, flush=True)

def main():
    registry = PreloadedSubscriptionRegistry(SYMBOLS)
    node = (LiveNode.builder("LATTICE-L110-RECEIPT-001", TRADER_ID, Environment.SANDBOX).with_reconciliation(reconciliation=False).with_risk_engine_config(LiveRiskEngineConfig(bypass=True)).add_data_client(None, BinanceDataClientFactory(), BinanceDataClientConfig(product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET)).build())
    node.add_strategy(TradingReconnectStrategy(Config(instrument_ids=SYMBOLS), registry)); node.run(); return 0
if __name__ == "__main__": raise SystemExit(main())
