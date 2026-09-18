#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Credential-free NT rc4 QuoteTick receipt using the unified native boundary.

This is receipt-only: public TESTNET market data, no ExecutionClient, no orders.
"""
from __future__ import annotations

from datetime import timedelta
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "target/release"))
import lattice_py
from nautilus_trader.adapters.binance import (
    BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment, BinanceProductType,
)
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import InstrumentId, QuoteTick, TraderId
from nautilus_trader.trading import Strategy
from scripts.runtime_quote_state import RuntimeQuoteStateStore
from scripts.signal_state_store import SignalStateStore

SYMBOLS = ("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE")
TICK_SIZE = {"BTCUSDT-PERP.BINANCE": 0.10, "ETHUSDT-PERP.BINANCE": 0.01}
TRADER_ID = TraderId.from_str("LATTICE-TESTNET-QUOTE-001")


def quote_receipt_status(states: dict, orders_submitted: int, callback_errors: int) -> str:
    if orders_submitted != 0 or callback_errors != 0 or not states:
        return "BLOCKED"
    if any(state.get("quotes", 0) <= 0 or state.get("signals", 0) <= 0 for state in states.values()):
        return "BLOCKED"
    if any(state.get(key, 0) != 0 for state in states.values() for key in ("quote_errors", "signal_errors", "non_passive")):
        return "BLOCKED"
    return "PASS_RECEIPT_ONLY"


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_ids", "duration_secs")

    def __new__(cls, *args: object, **kwargs: object):
        for key in cls._CUSTOM_FIELDS:
            kwargs.pop(key, None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_ids: tuple[str, ...], duration_secs: int = 20, **_kwargs: object) -> None:
        super().__init__()
        self.instrument_ids = instrument_ids
        self.duration_secs = duration_secs


class QuoteReceiptStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.states = {
            InstrumentId.from_str(value): {
                "quotes": 0, "signals": 0, "quote_errors": 0, "signal_errors": 0,
                "non_passive": 0, "last_error": None,
            }
            for value in config.instrument_ids
        }
        self.orders_submitted = 0
        self.callback_errors = 0
        self.signal_state = SignalStateStore(tuple(str(key) for key in self.states))
        self.runtime_quote_state = RuntimeQuoteStateStore(tuple(str(key) for key in self.states))

    def on_start(self) -> None:
        for instrument in self.states:
            self.subscribe_quotes(instrument)
        self.clock.set_timer(
            name="lattice_quote_receipt_stop",
            interval=timedelta(seconds=self.config.duration_secs),
            callback=self._stop_timer,
            fire_immediately=False,
        )

    def _stop_timer(self, _event=None) -> None:
        self.shutdown_system("bounded native TESTNET QuoteTick receipt complete")

    def on_quote(self, quote: QuoteTick) -> None:
        state = self.states.get(quote.instrument_id)
        if state is None:
            self.callback_errors += 1
            return
        try:
            bid_px = float(quote.bid_price)
            ask_px = float(quote.ask_price)
            if bid_px <= 0.0 or ask_px <= bid_px:
                state["non_passive"] += 1
                raise ValueError("invalid QuoteTick top of book")
            mid = (bid_px + ask_px) / 2.0
            sequence = state["signals"] + 1
            plan = lattice_py.compute_signal_quote_plan(
                str(quote.instrument_id),
                [(bid_px, 1.0, ask_px, 1.0)],
                sequence,
                int(quote.ts_event),
                [mid],
                int(quote.ts_event),
                0,
                None,
                None,
                None,
                None,
                None,
                None,
                0.0,
                mid,
                1.0,
                1.0,
                0.1,
                1.0,
                0.0002,
                0.0002,
                TICK_SIZE[str(quote.instrument_id)],
                0.001,
                0.0,
                0.0,
                0.0,
                0.0,
            )
            state["signals"] += 1
            self.signal_state.update(
                str(quote.instrument_id), sequence,
                ofi=plan["signal_ofi"],
                queue_pressure=plan["signal_queue_pressure"],
                realized_volatility=plan["signal_realized_volatility"],
            )
            runtime_state = self.runtime_quote_state.for_instrument(str(quote.instrument_id))
            runtime_state.record_signal(
                sequence,
                ofi=plan["signal_ofi"],
                queue_pressure=plan["signal_queue_pressure"],
                realized_volatility=plan["signal_realized_volatility"],
            )
            if plan["source_sequence"] != sequence:
                raise RuntimeError(
                    f"quote plan sequence mismatch: source={plan['source_sequence']} expected={sequence}"
                )
            if plan["bid_price"] >= ask_px or plan["ask_price"] <= bid_px or plan["bid_price"] >= plan["ask_price"]:
                state["non_passive"] += 1
                raise RuntimeError("quote plan not passive")
            tick = TICK_SIZE[str(quote.instrument_id)]
            if any(abs(plan[key] / tick - round(plan[key] / tick)) > 1e-8 for key in ("bid_price", "ask_price")):
                state["non_passive"] += 1
                raise RuntimeError("quote plan not quantized")
            runtime_state.record_quote(
                sequence,
                bid_price=plan["bid_price"],
                ask_price=plan["ask_price"],
            )
            state["quotes"] += 1
        except Exception as error:
            state["signal_errors"] += 1
            state["last_error"] = f"{type(error).__name__}: {error}"

    def submit_order(self, *args, **kwargs):
        self.orders_submitted += 1
        raise AssertionError("QuoteTick receipt-only runner attempted order submission")

    def on_stop(self) -> None:
        result = {
            "phase": "L49 NT rc4 formal on_quote unified-boundary receipt-only",
            "symbols": list(SYMBOLS),
            "states": {str(key): value for key, value in self.states.items()},
            "signal_state": {key: value.__dict__ for key, value in ((str(instrument), self.signal_state.get(str(instrument))) for instrument in self.states)},
            "signal_state_ready": self.signal_state.all_ready(),
            "runtime_quote_state": self.runtime_quote_state.snapshots(),
            "callback_errors": self.callback_errors,
            "orders_submitted": self.orders_submitted,
            "execution_client": False,
            "credentials_used": False,
            "status": quote_receipt_status(self.states, self.orders_submitted, self.callback_errors) if self.signal_state.all_ready() else "BLOCKED",
            "evidence_boundary": "NT LiveNode + native BinanceDataClient public TESTNET QuoteTick only; unified Rust/PyO3 signal-to-quote boundary; no ExecutionClient and no order side effect.",
        }
        print(json.dumps(result, sort_keys=True), flush=True)


def main() -> int:
    node = (
        LiveNode.builder("LATTICE-TESTNET-QUOTE-001", TRADER_ID, Environment.SANDBOX)
        .with_reconciliation(reconciliation=False)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=True))
        .add_data_client(
            None,
            BinanceDataClientFactory(),
            BinanceDataClientConfig(product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET),
        )
        .build()
    )
    node.add_strategy(QuoteReceiptStrategy(Config(instrument_ids=SYMBOLS, duration_secs=20)))
    node.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
