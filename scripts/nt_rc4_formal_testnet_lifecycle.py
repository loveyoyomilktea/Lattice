#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice controlled Binance Futures TESTNET lifecycle.

This runner is intentionally one-symbol and one-order. It loads credentials
only from the protected ACCOUNT-A file, never prints them, and performs final
remote readback after shutdown.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
from datetime import timedelta
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "target" / "release"))

from lattice_py import PyFlattenTracker as RustFlattenTracker
from nautilus_trader.adapters.binance import BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment, BinanceExecutionClientConfig, BinanceExecutionClientFactory, BinanceProductType
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import AccountId, InstrumentId, OmsType, OrderSide, OrderStatus, Price, Quantity, TimeInForce, TraderId, Venue
from nautilus_trader.trading import Strategy
from scripts.binance_rest_safety import safe_urlopen

ACCOUNT_DIR = Path("/etc/trading-prod/ACCOUNT-A")
CREDENTIALS = ACCOUNT_DIR / "credentials.env"
INSTRUMENT_ID = InstrumentId.from_str("BTCUSDT-PERP.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-TESTNET-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-TESTNET-001")
VENUE = Venue.from_str("BINANCE")
BASE_URL = "https://testnet.binancefuture.com"


def request_lifecycle_shutdown(strategy: Strategy) -> None:
    """Stop the LiveNode after the bounded lifecycle reaches a flat state."""
    strategy.shutdown_system("bounded TESTNET lifecycle complete")


def defer_lifecycle_shutdown(strategy: Strategy) -> None:
    """Leave the fill callback before stopping the LiveNode."""
    callback = lambda _event: request_lifecycle_shutdown(strategy)
    strategy.clock.set_timer(
        name="lattice_lifecycle_shutdown",
        interval=timedelta(milliseconds=100),
        callback=callback,
        fire_immediately=False,
    )


def schedule_entry_timeout(strategy: Strategy) -> None:
    """Ensure an accepted-but-unfilled entry is canceled by wall time."""
    callback = lambda event: strategy.cancel_unfilled_entry(event)
    strategy.clock.set_timer(
        name="lattice_entry_timeout",
        interval=timedelta(seconds=30),
        callback=callback,
        fire_immediately=False,
    )


def cancel_runner_timers(strategy: Strategy) -> None:
    """Cancel timers owned by this bounded runner before node shutdown."""
    strategy.clock.cancel_timer("lattice_lifecycle_shutdown")
    strategy.clock.cancel_timer("lattice_entry_timeout")


def entry_quantity() -> str:
    raw = os.environ.get("LATTICE_TESTNET_ENTRY_QTY", "0.003")
    try:
        quantity = Decimal(raw)
    except Exception as error:
        raise RuntimeError("LATTICE_TESTNET_ENTRY_QTY must be a decimal") from error
    if not quantity.is_finite() or quantity <= 0:
        raise RuntimeError("LATTICE_TESTNET_ENTRY_QTY must be positive and finite")
    return format(quantity, "f")


def entry_price(quote):
    below_bid_ticks = int(os.environ.get("LATTICE_TESTNET_BELOW_BID_TICKS", "0"))
    if below_bid_ticks < 0:
        raise RuntimeError("LATTICE_TESTNET_BELOW_BID_TICKS must be non-negative")
    if below_bid_ticks:
        return Price.from_decimal(
            quote.bid_price.as_decimal() - Decimal("0.10") * below_bid_ticks
        )
    if os.environ.get("LATTICE_TESTNET_INSIDE_SPREAD") != "1":
        return quote.bid_price
    candidate = quote.ask_price.as_decimal() - Decimal("0.10")
    if candidate <= quote.bid_price.as_decimal():
        return quote.bid_price
    return Price.from_decimal(candidate)


def load_credentials() -> tuple[str, str]:
    values: dict[str, str] = {}
    for line in CREDENTIALS.read_text().splitlines():
        item = line.strip()
        if item and not item.startswith("#") and "=" in item:
            key, value = item.split("=", 1)
            values[key] = value.strip().strip('"').strip("'")
    key = values.get("BINANCE_API_KEY", "")
    secret = values.get("BINANCE_API_SECRET", "")
    if not key or not secret:
        raise RuntimeError("protected Binance credentials are incomplete")
    return key, secret


def signed_request(method: str, path: str, key: str, secret: str, params: dict[str, object] | None = None) -> object:
    params = {**(params or {}), "timestamp": int(time.time() * 1000), "recvWindow": 5_000}
    query = urllib.parse.urlencode(params)
    params["signature"] = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        BASE_URL + path + "?" + urllib.parse.urlencode(params),
        headers={"X-MBX-APIKEY": key},
        method=method,
    )
    with safe_urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode())


def signed_get(path: str, key: str, secret: str) -> object:
    return signed_request("GET", path, key, secret)


def cleanup_remote(key: str, secret: str) -> dict[str, object]:
    open_orders = signed_get("/fapi/v1/openOrders", key, secret)
    canceled = []
    for order in open_orders:
        canceled.append(
            signed_request(
                "DELETE",
                "/fapi/v1/order",
                key,
                secret,
                {"symbol": order["symbol"], "orderId": order["orderId"]},
            )
        )
    remaining = signed_get("/fapi/v1/openOrders", key, secret)
    positions = signed_get("/fapi/v2/positionRisk", key, secret)
    nonzero_positions = [
        position
        for position in positions
        if Decimal(str(position.get("positionAmt", "0"))) != 0
    ]
    return {
        "canceled_open_orders": len(canceled),
        "remaining_open_orders": len(remaining),
        "nonzero_positions": len(nonzero_positions),
        "remote_terminal_clean": not remaining and not nonzero_positions,
    }


def cancel_unfilled_entry(strategy: Strategy) -> None:
    """Cancel an accepted entry once the bounded no-fill threshold is reached."""
    if (
        strategy.order is not None
        and strategy.accepted > 0
        and strategy.flatten_order is None
        and strategy.quote_ticks >= 60
    ):
        strategy.cancel_order(strategy.order.client_order_id)


def finalize_entry_if_terminal(strategy: Strategy, client_order_id, shutdown_callback) -> None:
    """Finalize partial entry target at terminal state and shut down if flat."""
    if strategy.order is None or client_order_id != strategy.order.client_order_id:
        return
    strategy.flatten_tracker.finalize_entry()
    if strategy.flatten_tracker.is_flat():
        shutdown_callback("shutdown")


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ()


class FormalTestnetStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.order = None
        self.flatten_order = None
        self.flatten_orders = {}
        self.entry_quantity = entry_quantity()
        self.flatten_tracker = RustFlattenTracker(float(self.entry_quantity))
        self.quote_ticks = 0
        self.submit_requests = 0
        self.submitted = 0
        self.accepted = 0
        self.canceled = 0
        self.filled = 0
        self.flatten_submitted = 0
        self.flatten_filled = 0
        self.position_closed = 0
        self.entry_timeout_scheduled = False
        self.errors: list[str] = []

    def cancel_unfilled_entry(self, _event=None) -> None:
        cancel_unfilled_entry(self)

    def on_start(self) -> None:
        self.subscribe_quotes(INSTRUMENT_ID)

    def on_quote(self, quote) -> None:
        self.quote_ticks += 1
        if self.order is not None:
            cancel_unfilled_entry(self)
            return
        try:
            self.order = self.order_factory.limit(
                instrument_id=INSTRUMENT_ID,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str(self.entry_quantity),
                price=entry_price(quote),
                time_in_force=TimeInForce.GTC,
                post_only=True,
            )
            self.submit_requests += 1
            self.submit_order(self.order)
            if not self.entry_timeout_scheduled:
                schedule_entry_timeout(self)
                self.entry_timeout_scheduled = True
        except Exception as error:
            self.errors.append(f"submit:{type(error).__name__}:{error}")

    def on_order_submitted(self, event) -> None:
        self.submitted += 1
        if event.client_order_id in self.flatten_orders:
            self.flatten_submitted += 1

    def on_order_accepted(self, _event) -> None:
        self.accepted += 1

    def on_order_canceled(self, event) -> None:
        self.canceled += 1
        if self.order is not None and event.client_order_id == self.order.client_order_id:
            if self.flatten_order is None:
                defer_lifecycle_shutdown(self)
            else:
                finalize_entry_if_terminal(
                    self,
                    event.client_order_id,
                    lambda _reason: defer_lifecycle_shutdown(self),
                )

    def on_order_expired(self, event) -> None:
        if self.order is not None and event.client_order_id == self.order.client_order_id:
            finalize_entry_if_terminal(
                self,
                event.client_order_id,
                lambda _reason: defer_lifecycle_shutdown(self),
            )

    def on_order_filled(self, event) -> None:
        self.filled += 1
        if self.order is not None and event.client_order_id == self.order.client_order_id:
            uncovered = self.flatten_tracker.record_entry_fill(float(event.last_qty))
            if uncovered is not None:
                self.flatten_tracker.submit_flatten(uncovered)
                self.flatten_order = self.order_factory.market(
                    instrument_id=INSTRUMENT_ID,
                    order_side=OrderSide.SELL,
                    quantity=Quantity.from_str(str(uncovered)),
                    reduce_only=True,
                )
                self.flatten_orders[self.flatten_order.client_order_id] = self.flatten_order
                self.submit_order(self.flatten_order)
        elif event.client_order_id in self.flatten_orders:
            self.flatten_tracker.record_flatten_fill(float(event.last_qty))
            self.flatten_filled += 1
            if self.flatten_tracker.is_flat():
                defer_lifecycle_shutdown(self)

    def on_position_closed(self, _event) -> None:
        self.position_closed += 1

    def on_order_rejected(self, event) -> None:
        self.errors.append(f"rejected:{event}")

    def on_stop(self) -> None:
        cancel_runner_timers(self)
        if self.order is not None and self.order.status in {
            OrderStatus.SUBMITTED,
            OrderStatus.ACCEPTED,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.PENDING_UPDATE,
        }:
            self.cancel_order(self.order.client_order_id)
        for flatten_order in self.flatten_orders.values():
            if flatten_order.status in {
                OrderStatus.SUBMITTED,
                OrderStatus.ACCEPTED,
                OrderStatus.PARTIALLY_FILLED,
                OrderStatus.PENDING_UPDATE,
            }:
                self.cancel_order(flatten_order.client_order_id)
        print({
            "phase": "L10.3 formal NT rc4 Binance Futures TESTNET lifecycle",
            "instrument": str(INSTRUMENT_ID),
            "quote_ticks": self.quote_ticks,
            "submit_requests": self.submit_requests,
            "submitted": self.submitted,
            "accepted": self.accepted,
            "canceled": self.canceled,
            "filled": self.filled,
            "flatten_submitted": self.flatten_submitted,
            "flatten_filled": self.flatten_filled,
            "position_closed": self.position_closed,
            "normal_post_only": None if self.order is None else bool(self.order.is_post_only),
            "normal_reduce_only": None if self.order is None else bool(self.order.is_reduce_only),
            "flatten_reduce_only": None if self.flatten_order is None else bool(self.flatten_order.is_reduce_only),
            "errors": self.errors,
        }, flush=True)


def main() -> int:
    key, secret = load_credentials()
    preflight = {
        "account": signed_get("/fapi/v2/account", key, secret),
        "orders": signed_get("/fapi/v1/openOrders", key, secret),
        "positions": signed_get("/fapi/v2/positionRisk", key, secret),
        "mode": signed_get("/fapi/v1/positionSide/dual", key, secret),
    }
    if preflight["orders"] or any(Decimal(str(p.get("positionAmt", "0"))) != 0 for p in preflight["positions"]):
        raise RuntimeError("remote state is not empty; refusing order-enabled start")
    if preflight["mode"].get("dualSidePosition") is not True:
        raise RuntimeError("remote Hedge Mode is not enabled")
    if preflight["account"].get("canTrade") is not True:
        raise RuntimeError("remote account cannot trade")

    node = (
        LiveNode.builder("LATTICE-TESTNET-001", TRADER_ID, Environment.LIVE)
        .with_reconciliation(reconciliation=True)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=False))
        .add_data_client(
            None,
            BinanceDataClientFactory(),
            BinanceDataClientConfig(
                product_type=BinanceProductType.USD_M,
                environment=BinanceEnvironment.TESTNET,
                api_key=key,
                api_secret=secret,
            ),
        )
        .add_exec_client(
            None,
            BinanceExecutionClientFactory(),
            BinanceExecutionClientConfig(
                account_id=ACCOUNT_ID,
                product_type=BinanceProductType.USD_M,
                environment=BinanceEnvironment.TESTNET,
                api_key=key,
                api_secret=secret,
                oms_type=OmsType.HEDGING,
                use_position_ids=True,
                use_ws_trading=True,
            ),
        )
        .build()
    )
    node.add_strategy(FormalTestnetStrategy(Config()))
    try:
        node.run()
    finally:
        print({"phase": "L10 remote terminal cleanup", **cleanup_remote(key, secret)}, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
