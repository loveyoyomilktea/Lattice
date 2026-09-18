#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Bounded TESTNET execution-client/trading-stream capability receipt.

Runs signed preflight first, then starts native rc4 data + execution clients,
subscribes to public L2 for mutable development fixtures, and requests bounded
trading-stream reconnects. It never submits orders.
"""
from __future__ import annotations
from datetime import timedelta
from pathlib import Path
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "target/release")]
from nautilus_trader.adapters.binance import (
    BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment,
    BinanceExecutionClientConfig, BinanceExecutionClientFactory,
    BinanceProductType,
)
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import AccountId, BookType, ClientId, InstrumentId, OmsType, TraderId
from nautilus_trader.trading import Strategy
from scripts.nt_rc4_formal_testnet_multisymbol import (
    ACCOUNT_DIR, CREDENTIALS, BASE_URL, DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS,
    load_credentials, preflight, public_exchange_info,
)

SYMBOLS = tuple(f"{symbol}-PERP.BINANCE" for symbol in DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS)
TRADER_ID = TraderId.from_str("LATTICE-L111-RECEIPT-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-TESTNET-001")

class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids", "duration_secs")
    def __new__(cls, *args, **kwargs):
        for key in cls._CUSTOM_FIELDS:
            kwargs.pop(key, None)
        return super().__new__(cls, *args, **kwargs)
    def __init__(self, instrument_ids, duration_secs=60, **_kwargs):
        super().__init__()
        self.instrument_ids = instrument_ids
        self.duration_secs = duration_secs

class CapabilityStrategy(Strategy):
    def __new__(cls, config, registry): return super().__new__(cls, config)
    def __init__(self, config, registry):
        super().__init__(config)
        self.registry = registry
        self.ids = tuple(InstrumentId.from_str(value) for value in config.instrument_ids)
        self.events = {str(item): 0 for item in self.ids}
        self.reconnect_requests = 0
        self.reconnect_log = []
        self.errors = []
        self.orders_submitted = 0
    def on_start(self):
        for instrument in self.ids:
            self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)
        self.clock.set_timer(name="l111_stop", interval=timedelta(seconds=self.config.duration_secs), callback=self._stop, fire_immediately=False)
    def _stop(self, _event=None):
        self.shutdown_system("bounded L111 capability receipt complete")
    def on_book_deltas(self, deltas):
        key = str(deltas.instrument_id)
        self.events[key] = self.events.get(key, 0) + 1
        # Three bounded requests; no order path exists in this strategy.
        if key == SYMBOLS[0] and self.events[key] in (20, 200, 300) and self.reconnect_requests < 3:
            try:
                index = self.reconnect_requests + 1
                self.reconnect_socket(ClientId.from_str("BINANCE"), "binance-futures-trading")
                self.reconnect_requests = index
                self.reconnect_log.append({"request_index": index, "endpoint": "binance-futures-trading", "trigger_events": self.events[key], "accepted": True})
            except Exception as error:
                self.errors.append({"type": type(error).__name__, "text": str(error), "trigger_events": self.events[key]})
    def submit_order(self, *args, **kwargs):
        self.orders_submitted += 1
        raise AssertionError("L111 capability receipt attempted an order")
    def on_stop(self):
        result = {
            "gate": "L111_signed_readonly_preflight_then_execution_client_capability_resolution",
            "status": "PASS_TESTNET_RECEIPT_ONLY" if all(self.events.get(key, 0) > 0 for key in SYMBOLS) and self.reconnect_requests == 3 and not self.errors and self.orders_submitted == 0 else "PARTIAL_OR_BLOCKED",
            "environment": "Binance Futures TESTNET",
            "symbols": list(SYMBOLS), "events": self.events,
            "reconnect_requests": self.reconnect_requests, "reconnect_log": self.reconnect_log,
            "errors": self.errors, "execution_client": True, "orders_submitted": self.orders_submitted,
            "credentials_used": True,
            "evidence_boundary": "Native NT rc4 execution-client startup and bounded trading-stream reconnect capability only; no orders, fills, positions, or execution lifecycle proof",
        }
        print(json.dumps(result, sort_keys=True), flush=True)

def main():
    key, secret = load_credentials()
    readonly = preflight(key, secret, DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS)
    from decimal import Decimal
    if readonly["position_mode"] != "HEDGE" or readonly["orders"] or any(Decimal(str(p.get("positionAmt", "0"))) != 0 for p in readonly["positions"]):
        raise RuntimeError("L111 fail-closed: signed read-only preflight is not clean")
    node = (LiveNode.builder("LATTICE-L111-RECEIPT-001", TRADER_ID, Environment.LIVE)
        .with_reconciliation(reconciliation=True)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=False))
        .add_data_client(None, BinanceDataClientFactory(), BinanceDataClientConfig(product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET, api_key=key, api_secret=secret))
        .add_exec_client(None, BinanceExecutionClientFactory(), BinanceExecutionClientConfig(account_id=ACCOUNT_ID, product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET, api_key=key, api_secret=secret, oms_type=OmsType.HEDGING, use_position_ids=True, use_ws_trading=True))
        .build())
    node.add_strategy(CapabilityStrategy(Config(instrument_ids=SYMBOLS), object()))
    node.run()
    return 0

if __name__ == "__main__": raise SystemExit(main())
