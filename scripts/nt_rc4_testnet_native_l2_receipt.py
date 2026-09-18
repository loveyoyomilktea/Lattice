#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Bounded credential-free Binance Futures TESTNET native L2 receipt.

No credentials, no ExecutionClient, no orders. Uses NT LiveNode + native
BinanceDataClient against public TESTNET market data only.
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
from nautilus_trader.model import BookType, InstrumentId, TraderId
from nautilus_trader.trading import Strategy
from scripts.queue_context import build_queue_context
from scripts.queue_proxy_stats import summarize_queue_proxy
from scripts.runtime_quote_state import RuntimeQuoteStateStore
from scripts.micro_alpha_shadow import FutureMidShadowTracker
from scripts.micro_alpha_cohort import FrozenShadowCohort
from scripts.signal_state_store import SignalStateStore

def trade_side_for_quote(quote_side: str, aggressor_side: str) -> bool:
    if quote_side not in ("BUY", "SELL") or aggressor_side not in ("BUY", "SELL"):
        raise ValueError("invalid quote or aggressor side")
    return quote_side != aggressor_side

SYMBOLS = ("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE")
TICK_SIZE = {"BTCUSDT-PERP.BINANCE": 0.10, "ETHUSDT-PERP.BINANCE": 0.01}
TRADER_ID = TraderId.from_str("LATTICE-TESTNET-RECEIPT-001")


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


class ReceiptStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.states = {InstrumentId.from_str(value): {"deltas": 0, "ready": 0, "crossed": 0, "signals": 0, "signal_errors": 0, "quotes": 0, "quote_errors": 0, "quantized": 0, "non_passive": 0, "admissions": 0, "admission_rejections": 0, "last_sequence": None, "last_error": None, "previous_levels": None, "prices": []} for value in config.instrument_ids}
        self.orders_submitted = 0
        self.callback_errors = 0
        self.signal_state = SignalStateStore(tuple(str(key) for key in self.states))
        self.runtime_quote_state = RuntimeQuoteStateStore(tuple(str(key) for key in self.states))
        self.shadow_tracker = FutureMidShadowTracker(
            tuple(str(key) for key in self.states), horizons_ms=(1_000, 5_000, 15_000)
        )
        self.shadow_results: list[dict[str, object]] = []
        self.cohort = FrozenShadowCohort(
            tuple(str(key) for key in self.states), horizons_ms=(1_000, 5_000, 15_000)
        )
        self.cohort_results: list[dict[str, object]] = []
        self.trade_counts = {str(instrument): 0 for instrument in self.states}
        self.last_trade_qty = {str(instrument): 0.0 for instrument in self.states}
        self.last_trade_aggressor = {str(instrument): None for instrument in self.states}
        self.queue_proxy = {str(instrument): 0.0 for instrument in self.states}
        self.queue_proxy_seen = {str(instrument): 0 for instrument in self.states}
        self.queue_proxy_positive = {str(instrument): 0 for instrument in self.states}
        self.queue_proxy_negative = {str(instrument): 0 for instrument in self.states}
        self.queue_proxy_min = {str(instrument): None for instrument in self.states}
        self.queue_proxy_max = {str(instrument): None for instrument in self.states}
        self.queue_proxy_history = {str(instrument): [] for instrument in self.states}

    def on_start(self) -> None:
        for instrument in self.states:
            self.subscribe_book_deltas(instrument, BookType.L2_MBP, managed=True)
            self.subscribe_trades(instrument)
        self.clock.set_timer(
            name="lattice_receipt_stop",
            interval=timedelta(seconds=self.config.duration_secs),
            callback=self._stop_timer,
            fire_immediately=False,
        )

    def _stop_timer(self, _event=None) -> None:
        self.shutdown_system("bounded native TESTNET receipt complete")

    def on_trade(self, trade) -> None:
        if str(trade.instrument_id) not in self.trade_counts:
            self.callback_errors += 1
            return
        instrument = str(trade.instrument_id)
        self.trade_counts[instrument] += 1
        self.last_trade_qty[instrument] = float(trade.size)
        self.last_trade_aggressor[instrument] = str(trade.aggressor_side)

    def on_book_deltas(self, deltas) -> None:
        state = self.states.get(deltas.instrument_id)
        if state is None:
            self.callback_errors += 1
            return
        state["deltas"] += 1
        state["last_sequence"] = int(deltas.sequence)
        book = self.cache.order_book(deltas.instrument_id)
        if book is None:
            return
        bid, ask = book.best_bid_price(), book.best_ask_price()
        if bid is None or ask is None:
            return
        bid_px, ask_px = float(bid), float(ask)
        if bid_px >= ask_px:
            state["crossed"] += 1
            return
        state["ready"] += 1
        try:
            bids, asks = tuple(book.bids()), tuple(book.asks())
            levels = [(float(b.price), float(b.size()), float(a.price), float(a.size())) for b, a in zip(bids, asks)]
            mid = (bid_px + ask_px) / 2.0
            logical_sequence = state["signals"] + 1
            prices = (state["prices"] + [mid])[-32:]
            signal = lattice_py.build_signal_snapshot(
                levels, logical_sequence, int(deltas.ts_event), prices, int(deltas.ts_event), 0,
                state["previous_levels"], None, None, None, None, None,
            )
            state["signals"] += 1
            self.signal_state.update(
                str(deltas.instrument_id), logical_sequence,
                ofi=signal["ofi"],
                queue_pressure=signal["queue_pressure"],
                realized_volatility=signal["realized_volatility"],
            )
            runtime_state = self.runtime_quote_state.for_instrument(str(deltas.instrument_id))
            runtime_state.record_signal(
                logical_sequence,
                ofi=signal["ofi"],
                queue_pressure=signal["queue_pressure"],
                realized_volatility=signal["realized_volatility"],
            )
            self.shadow_tracker.observe_signal(
                str(deltas.instrument_id),
                signal_name="obi",
                signal_value=signal["obi"],
                side="BUY" if signal["obi"] >= 0.0 else "SELL",
                sequence=logical_sequence,
                event_ts_ns=int(deltas.ts_event),
                entry_mid=mid,
            )
            cohort_side = "BUY" if signal["obi"] >= 0.0 else "SELL"
            self.cohort.observe(
                str(deltas.instrument_id),
                sequence=logical_sequence,
                event_ts_ns=int(deltas.ts_event),
                entry_mid=mid,
                baseline_value=signal["obi"],
                candidate_value=signal["obi"] + 0.25 * signal["ofi"],
                baseline_reservation=mid + 0.1 * signal["obi"],
                candidate_reservation=mid + 0.1 * signal["obi"] + 0.025 * signal["ofi"],
                baseline_side=cohort_side,
                candidate_side=cohort_side,
            )
            state["previous_levels"] = levels
            state["prices"] = list(prices)
            if signal["sequence"] != logical_sequence:
                raise RuntimeError("signal logical sequence mismatch")
            bid_size, ask_size = float(bids[0].size()), float(asks[0].size())
            aggressor = self.last_trade_aggressor[str(deltas.instrument_id)]
            if aggressor in ("BUY", "SELL"):
                context = build_queue_context(
                    "BUY", own_ahead=0.0, bid_size=bid_size, ask_size=ask_size,
                    trade_qty=self.last_trade_qty[str(deltas.instrument_id)],
                    aggressor_side=aggressor,
                )
                queue_result = lattice_py.build_signal_snapshot(
                    levels, logical_sequence, int(deltas.ts_event), prices, int(deltas.ts_event), 0,
                    state["previous_levels"], context["own_ahead"], context["same_side_depth"],
                    context["opposite_depth"], context["recent_trade_qty"], context["same_side_trade"],
                )
                runtime_state.record_queue_context(context)
                proxy = queue_result["queue_pressure"]
                instrument = str(deltas.instrument_id)
                self.queue_proxy[instrument] = proxy
                self.queue_proxy_history[instrument].append(proxy)
                stats = summarize_queue_proxy(self.queue_proxy_history[instrument])
                self.queue_proxy_seen[instrument] = stats["count"]
                self.queue_proxy_positive[instrument] = stats["positive"]
                self.queue_proxy_negative[instrument] = stats["negative"]
                self.queue_proxy_min[instrument] = stats["min"]
                self.queue_proxy_max[instrument] = stats["max"]
            micro = (bid_px * ask_size + ask_px * bid_size) / (bid_size + ask_size)
            quote = lattice_py.compute_quote_plan_with_signals(
                str(deltas.instrument_id), bid_px, ask_px, bid_size, ask_size,
                micro, signal["obi"], logical_sequence, 0.0, (bid_px + ask_px) / 2.0,
                1.0, 1.0, 1_000.0, 0.001, 0.1, 0.0002, TICK_SIZE[str(deltas.instrument_id)], 0.001,
                0.2, 0.0, 0.0, 0.0,
            )
            tick = TICK_SIZE[str(deltas.instrument_id)]
            if quote["source_sequence"] != logical_sequence:
                raise RuntimeError("quote logical sequence mismatch")
            if abs(quote["bid_price"] / tick - round(quote["bid_price"] / tick)) > 1e-8 or abs(quote["ask_price"] / tick - round(quote["ask_price"] / tick)) > 1e-8:
                raise RuntimeError("quote not quantized")
            if quote["bid_price"] >= ask_px or quote["ask_price"] <= bid_px or quote["bid_price"] >= quote["ask_price"]:
                state["non_passive"] += 1
                raise RuntimeError("quote not passive")
            runtime_state.record_quote(
                logical_sequence,
                bid_price=quote["bid_price"],
                ask_price=quote["ask_price"],
            )
            self.shadow_results.extend(
                self.shadow_tracker.on_quote(
                    str(deltas.instrument_id),
                    sequence=int(deltas.sequence),
                    event_ts_ns=int(deltas.ts_event),
                    mid=mid,
                )
            )
            self.cohort_results.extend(
                self.cohort.on_quote(
                    str(deltas.instrument_id),
                    sequence=int(deltas.sequence),
                    event_ts_ns=int(deltas.ts_event),
                    mid=mid,
                )
            )
            state["quotes"] += 1
            state["quantized"] += 1
            admission = lattice_py.admit_quote(
                str(deltas.instrument_id), (bid_px + ask_px) / 2.0, 0.001, True, False,
                0.0, 0.0, 0.0, (bid_px + ask_px) / 2.0, 1_000.0, 1_000.0, 8.0, 2.0, 1.0, 3.0,
            )
            if admission == "allowed":
                state["admissions"] += 1
            else:
                state["admission_rejections"] += 1
        except Exception as error:
            if state["signals"] > state["quotes"]:
                state["quote_errors"] += 1
            else:
                state["signal_errors"] += 1
            state["last_error"] = f"{type(error).__name__}: {error}"

    def submit_order(self, *args, **kwargs):
        self.orders_submitted += 1
        raise AssertionError("receipt-only runner attempted order submission")

    def on_stop(self) -> None:
        shadow_by_key: dict[tuple[str, int], list[float]] = {}
        for result in self.shadow_results:
            shadow_by_key.setdefault((str(result["instrument"]), int(result["horizon_ms"])), []).append(float(result["directional_markout_bps"]))
        shadow_summary = {
            f"{instrument}|{horizon_ms}ms": {
                "count": len(values),
                "mean_directional_markout_bps": sum(values) / len(values),
            }
            for (instrument, horizon_ms), values in sorted(shadow_by_key.items())
        }
        shadow_signal_counts = {
            str(instrument): self.shadow_tracker.pending_count(str(instrument))
            for instrument in self.states
        }
        result = {
            "phase": "L21 Binance Futures TESTNET native L2 quote-plan receipt-only",
            "symbols": list(SYMBOLS),
            "states": {
                str(key): {
                    field: value
                    for field, value in state.items()
                    if field not in ("previous_levels", "prices")
                }
                for key, state in self.states.items()
            },
            "signal_state": {
                str(instrument): None
                if (value := self.signal_state.get(str(instrument))) is None
                else value.__dict__
                for instrument in self.states
            },
            "signal_state_ready": self.signal_state.all_ready(),
            "runtime_quote_state": self.runtime_quote_state.snapshots(),
            "shadow_attribution": {
                "status": "SHADOW_ONLY",
                "resolved_label_count": len(self.shadow_results),
                "pending_observation_count": self.shadow_tracker.pending_count(),
                "by_instrument_horizon": shadow_summary,
                "signal_counts_pending_by_instrument": shadow_signal_counts,
                "affects_default_quote": False,
            },
            "frozen_baseline_candidate": {
                **self.cohort.summary(),
                "resolved_label_count": len(self.cohort_results),
                "pending_pair_count": self.cohort.pending_count(),
                "candidate_definition": "obi + 0.25 * ofi; reservation += 0.025 * ofi",
            },
            "trade_counts": {str(key): value for key, value in self.trade_counts.items()},
            "queue_proxy": self.queue_proxy,
            "queue_proxy_seen": self.queue_proxy_seen,
            "queue_proxy_positive": self.queue_proxy_positive,
            "queue_proxy_negative": self.queue_proxy_negative,
            "queue_proxy_min": self.queue_proxy_min,
            "queue_proxy_max": self.queue_proxy_max,
            "default_quote_queue_weight": 0.0,
            "queue_proxy_promoted": False,
            "callback_errors": self.callback_errors,
            "orders_submitted": self.orders_submitted,
            "execution_client": False,
            "credentials_used": False,
            "status": "PASS_NATIVE_TESTNET_L2_TRADE_RECEIPT_ONLY" if self.signal_state.all_ready() and all(count > 0 for count in self.trade_counts.values()) and all(count > 0 for count in self.queue_proxy_seen.values()) and all(
                value["deltas"] > 0 and value["ready"] > 0 and value["crossed"] == 0
                and value["signals"] > 0 and value["signal_errors"] == 0
                and value["quotes"] > 0 and value["quote_errors"] == 0
                and value["quantized"] > 0 and value["non_passive"] == 0
                and value["admissions"] > 0 and value["admission_rejections"] == 0
                for value in self.states.values()
            ) and self.callback_errors == 0 and self.orders_submitted == 0 else "BLOCKED",
            "evidence_boundary": "NT LiveNode + native BinanceDataClient public TESTNET L2 only; no ExecutionClient, no credentials, no order side effect.",
        }
        print(json.dumps(result, sort_keys=True), flush=True)


def main() -> int:
    node = (
        LiveNode.builder("LATTICE-TESTNET-RECEIPT-001", TRADER_ID, Environment.SANDBOX)
        .with_reconciliation(reconciliation=False)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=True))
        .add_data_client(
            None,
            BinanceDataClientFactory(),
            BinanceDataClientConfig(
                product_type=BinanceProductType.USD_M,
                environment=BinanceEnvironment.TESTNET,
            ),
        )
        .build()
    )
    node.add_strategy(ReceiptStrategy(Config(instrument_ids=SYMBOLS, duration_secs=20)))
    node.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
