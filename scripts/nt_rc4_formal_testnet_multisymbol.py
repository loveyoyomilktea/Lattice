#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Controlled multi-symbol Binance Futures TESTNET runner (L10.11).

This is a formal TESTNET runner only, not production code. The unset-symbol
fallback is a development fixture and is intentionally not a final universe.
It submits at most one post-only entry per configured symbol; an external
supervisor controls runtime/timeout.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid
from typing import Any, cast
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "target" / "release"))

from lattice_py import PyFlattenTracker as RustFlattenTracker
from lattice_py import evaluate_testnet_preflight as evaluate_native_testnet_preflight
from nautilus_trader.adapters.binance import (
    BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment,
    BinanceExecutionClientConfig, BinanceExecutionClientFactory,
    BinanceProductType,
)
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import (
    AccountId, ClientId, ClientOrderId, InstrumentId, OmsType, OrderSide, OrderStatus, Price, Quantity,
    TimeInForce, TraderId,
)
from nautilus_trader.trading import Strategy
from scripts.binance_rest_safety import DEFAULT_REQUEST_BUDGET, SharedReadbackCoordinator, safe_urlopen
from scripts.runtime_universe import plan_startup_admission

ACCOUNT_DIR = Path("/etc/trading-prod/ACCOUNT-A")
CREDENTIALS = ACCOUNT_DIR / "credentials.env"
BASE_URL = "https://testnet.binancefuture.com"
TRADER_ID = TraderId.from_str("LATTICE-TESTNET-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-TESTNET-001")
DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS = ("BTCUSDT", "ETHUSDT")
# Development-only fixture sizing; this is not a final universe or sizing policy.
DEFAULT_DEVELOPMENT_FIXTURE_QUANTITIES = {"BTCUSDT": "0.001", "ETHUSDT": "0.01"}
DEFAULT_ENTRY_QUANTITY = "0.001"


CLIENT_ORDER_ID_MAX_LENGTH = 36
_CLIENT_ID_ALLOWED = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


def _validate_scope_token(name: str, value: str) -> str:
    if not value or any(ch not in _CLIENT_ID_ALLOWED for ch in value):
        raise ValueError(f"{name} contains unsafe characters")
    return value


def client_order_id_for(lifecycle_id: str, owner_token: str, symbol: str) -> str:
    """Build one bounded, lossless client id used by submission and cleanup."""
    lifecycle_id = _validate_scope_token("lifecycle id", lifecycle_id)
    owner_token = _validate_scope_token("owner token", owner_token)
    symbol = _validate_scope_token("symbol", symbol)
    client_id = f"lc-{lifecycle_id}-{owner_token}-{symbol[:4]}"
    if len(client_id) > CLIENT_ORDER_ID_MAX_LENGTH:
        raise ValueError(f"client order id exceeds {CLIENT_ORDER_ID_MAX_LENGTH} characters")
    return client_id


def cleanup_identity() -> tuple[str, str]:
    """Return bounded scope tokens; never silently truncate a caller token."""
    lifecycle_id = os.environ.get("LATTICE_LIFECYCLE_ID", "").strip() or uuid.uuid4().hex[:8]
    owner_token = os.environ.get("LATTICE_OWNER_TOKEN", "").strip() or uuid.uuid4().hex[:8]
    _validate_scope_token("lifecycle id", lifecycle_id)
    _validate_scope_token("owner token", owner_token)
    # Validate the complete format before any order is submitted.
    client_order_id_for(lifecycle_id, owner_token, "SYMBOL")
    return lifecycle_id, owner_token


def order_matches_scope(order: dict[str, Any], lifecycle_id: str, owner_token: str) -> bool:
    """Strictly attribute a bounded exchange order to this lifecycle and owner."""
    if not lifecycle_id or not owner_token:
        return False
    client_id = order.get("clientOrderId", order.get("client_order_id"))
    prefix = f"lc-{lifecycle_id}-{owner_token}-"
    return (
        isinstance(client_id, str)
        and len(client_id) <= CLIENT_ORDER_ID_MAX_LENGTH
        and client_id.startswith(prefix)
        and 1 <= len(client_id[len(prefix):]) <= 4
    )


def cleanup_scope(lifecycle_id: str, owner_token: str, receipt: object) -> dict[str, object]:
    """Validate the takeover proof; missing/crashed receipts never authorize cleanup."""
    valid = (
        bool(lifecycle_id and owner_token)
        and isinstance(receipt, dict)
        and receipt.get("lifecycle_id") == lifecycle_id
        and receipt.get("owner_token") == owner_token
        and receipt.get("lease_valid") is True
    )
    return {"cleanup_authorized": valid, "lease_valid": valid,
            "remote_terminal_clean": False if not valid else bool(receipt.get("remote_terminal_clean"))}


def reconnect_endpoint() -> str:
    mode = os.environ.get("LATTICE_TESTNET_RECONNECT_ENDPOINT", "market").strip().lower()
    endpoints = {
        "market": "binance-futures-market-streams",
        "trading": "binance-futures-trading",
    }
    if mode not in endpoints:
        raise ValueError("LATTICE_TESTNET_RECONNECT_ENDPOINT must be market or trading")
    return endpoints[mode]


def reconnect_count() -> int:
    raw = os.environ.get("LATTICE_TESTNET_RECONNECT_COUNT", "1").strip()
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError("LATTICE_TESTNET_RECONNECT_COUNT must be an integer") from error
    if value < 1 or value > 10:
        raise ValueError("LATTICE_TESTNET_RECONNECT_COUNT must be between 1 and 10")
    return value


def flatten_delay_quotes() -> int:
    raw = os.environ.get("LATTICE_TESTNET_FLATTEN_DELAY_QUOTES", "0").strip()
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError("LATTICE_TESTNET_FLATTEN_DELAY_QUOTES must be an integer") from error
    if value < 0 or value > 10000:
        raise ValueError("LATTICE_TESTNET_FLATTEN_DELAY_QUOTES must be between 0 and 10000")
    return value


def entry_order_timeout_quotes() -> int:
    raw = os.environ.get("LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES", "1000").strip()
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError("LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES must be an integer") from error
    if value < 1 or value > 100000:
        raise ValueError("LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES must be between 1 and 100000")
    return value


def entry_order_expired(current_quote_ticks: int, submitted_quote_ticks: int, timeout_quotes: int) -> bool:
    if current_quote_ticks < submitted_quote_ticks or submitted_quote_ticks < 0 or timeout_quotes < 1:
        raise ValueError("quote age inputs must be ordered and positive")
    return current_quote_ticks - submitted_quote_ticks >= timeout_quotes


def flatten_waits_for_entry_terminal(*, entry_active: bool, entry_terminal: bool) -> bool:
    return bool(entry_active and not entry_terminal)


def entry_order_requires_cancel_before_flatten(*, entry_active: bool, entry_terminal: bool) -> bool:
    """Prevent late maker fills from arriving after a flatten submission."""
    return bool(entry_active and not entry_terminal)



def all_symbol_entries_terminal(states: tuple[object, ...] | list[object]) -> bool:
    return all(
        (state.entry_terminal and state.entry_quantity == 0)
        or (state.entry_quantity > 0 and state.tracker.is_flat())
        for state in states
    )


def entry_price(quote):
    if os.environ.get("LATTICE_TESTNET_INSIDE_SPREAD") != "1":
        return quote.bid_price
    candidate = quote.ask_price.as_decimal() - Decimal("0.10")
    if candidate <= quote.bid_price.as_decimal():
        return quote.bid_price
    return Price.from_decimal(candidate)


def parse_no_fill_symbols() -> frozenset[str]:
    raw = os.environ.get("LATTICE_TESTNET_NO_FILL_SYMBOLS", "")
    return frozenset(piece.strip().upper() for piece in raw.split(",") if piece.strip())


def no_fill_entry_price(quote):
    bid = quote.bid_price.as_decimal()
    exponent = bid.as_tuple().exponent
    quantum = Decimal(1).scaleb(exponent)
    candidate = (bid * Decimal("0.95")).quantize(quantum, rounding=ROUND_DOWN)
    return Price.from_decimal(candidate)


def entry_price_for_symbol(symbol: str, quote):
    if symbol.upper() in parse_no_fill_symbols():
        return no_fill_entry_price(quote)
    return entry_price(quote)


def entry_mid_price(quote) -> float:
    return float((quote.bid_price.as_decimal() + quote.ask_price.as_decimal()) / Decimal("2"))


def mid_markout_bps(side: str, entry_mid: float, horizon_mid: float) -> float:
    if not all(math.isfinite(value) and value > 0 for value in (entry_mid, horizon_mid)):
        raise ValueError("markout references must be positive and finite")
    if side == "BUY":
        signed_move = horizon_mid - entry_mid
    elif side == "SELL":
        signed_move = entry_mid - horizon_mid
    else:
        raise ValueError("side must be BUY or SELL")
    return signed_move / entry_mid * 10_000


def execution_price_deviation_bps(side: str, execution_price: float, reference_price: float) -> float:
    if not all(math.isfinite(value) and value > 0 for value in (execution_price, reference_price)):
        raise ValueError("execution references must be positive and finite")
    if side == "BUY":
        signed_move = execution_price - reference_price
    elif side == "SELL":
        signed_move = reference_price - execution_price
    else:
        raise ValueError("side must be BUY or SELL")
    return signed_move / reference_price * 10_000


def summarize_markouts(samples: list[dict[str, object]]) -> dict[str, object]:
    if not samples:
        raise ValueError("markout samples must not be empty")
    grouped: dict[str, list[float]] = defaultdict(list)
    values = []
    for sample in samples:
        validate_markout_sample(sample)
        value = mid_markout_bps(str(sample["side"]), float(sample["entry_mid"]), float(sample["horizon_mid"]))
        values.append(value)
        grouped[str(sample["instrument"])].append(value)
    return {
        "count": len(values),
        "mean_bps": sum(values) / len(values) if values else None,
        "by_instrument": {
            instrument: {"count": len(items), "mean_bps": sum(items) / len(items)}
            for instrument, items in grouped.items()
        },
    }


def summarize_markouts_with_gate(samples: list[dict[str, object]], min_samples: int) -> dict[str, object]:
    if min_samples < 1:
        raise ValueError("min_samples must be positive")
    result = summarize_markouts(samples)
    if result["count"] < min_samples:
        raise ValueError(f"insufficient markout samples: {result['count']} < {min_samples}")
    result["minimum_samples"] = min_samples
    return result


def summarize_attribution(samples: list[dict[str, object]]) -> dict[str, object]:
    """Aggregate independent markout, execution, flatten, and fee fields.

    This is research-only accounting.  Flatten execution deviation is measured
    against the persisted horizon mid, while realized net is execution-price
    PnL minus both fees.  It does not alter quote or admission behavior.
    """
    if not samples:
        raise ValueError("attribution samples must not be empty")
    markouts: list[float] = []
    entry_deviations: list[float] = []
    flatten_deviations: list[float] = []
    total_fees = 0.0
    total_realized_net = 0.0
    for sample in samples:
        validate_markout_sample(sample)
        try:
            entry_execution = float(sample["entry_execution_price"])
            flatten_execution = float(sample["flatten_execution_price"])
            quantity = float(sample["quantity"])
            entry_fee = float(sample["entry_fee"])
            flatten_fee = float(sample["flatten_fee"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("attribution execution, quantity, and fee fields must be numeric") from error
        if not all(math.isfinite(value) for value in (entry_execution, flatten_execution, quantity, entry_fee, flatten_fee)):
            raise ValueError("attribution fields must be finite")
        if entry_execution <= 0 or flatten_execution <= 0 or quantity <= 0 or entry_fee < 0 or flatten_fee < 0:
            raise ValueError("attribution prices and quantity must be positive; fees non-negative")
        side = str(sample["side"])
        markouts.append(mid_markout_bps(side, float(sample["entry_mid"]), float(sample["horizon_mid"])))
        entry_deviations.append(execution_price_deviation_bps(side, entry_execution, float(sample["entry_mid"])))
        flatten_deviations.append(execution_price_deviation_bps(side, flatten_execution, float(sample["horizon_mid"])))
        if side == "BUY":
            realized = (flatten_execution - entry_execution) * quantity
        else:
            realized = (entry_execution - flatten_execution) * quantity
        total_fees += entry_fee + flatten_fee
        total_realized_net += realized - entry_fee - flatten_fee
    count = len(samples)
    return {
        "count": count,
        "mean_mid_markout_bps": sum(markouts) / count,
        "mean_entry_execution_deviation_bps": sum(entry_deviations) / count,
        "mean_flatten_execution_deviation_bps": sum(flatten_deviations) / count,
        "total_fees": total_fees,
        "total_realized_net": total_realized_net,
    }


def execution_fill_fields(event: object) -> dict[str, float]:
    """Extract non-secret execution fields from a native NT fill event."""
    try:
        price = float(event.last_px.as_decimal())
        quantity = float(event.last_qty.as_decimal())
        fee = float(event.commission.as_decimal())
    except (AttributeError, TypeError, ValueError) as error:
        raise ValueError("fill event must provide finite price, quantity, and commission") from error
    if not all(math.isfinite(value) for value in (price, quantity, fee)):
        raise ValueError("fill event fields must be finite")
    if price <= 0 or quantity <= 0 or fee < 0:
        raise ValueError("fill price and quantity must be positive; commission non-negative")
    return {"price": price, "quantity": quantity, "fee": fee}


def validate_markout_sample(sample: dict[str, object]) -> bool:
    instrument = str(sample.get("instrument", "")).strip()
    side = str(sample.get("side", ""))
    try:
        entry_mid = float(sample["entry_mid"])
        horizon_mid = float(sample["horizon_mid"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("markout sample reference fields must be numeric") from error
    if not instrument or side not in {"BUY", "SELL"}:
        raise ValueError("markout sample requires instrument and BUY/SELL side")
    if not all(value > 0 and value == value and abs(value) != float("inf") for value in (entry_mid, horizon_mid)):
        raise ValueError("markout sample references must be positive and finite")
    return True


def _positive_decimal(raw: str, label: str) -> str:
    try:
        value = Decimal(raw.strip())
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{label} must be a decimal") from error
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{label} must be positive and finite")
    return format(value, "f")


def format_order_quantity(quantity: float, template: str) -> str:
    """Format a fill quantity using the configured decimal precision."""
    try:
        value = Decimal(str(quantity))
        template_decimal = Decimal(str(template))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("quantity and template must be decimal values") from error
    if not value.is_finite() or value <= 0 or not template_decimal.is_finite() or template_decimal <= 0:
        raise ValueError("quantity and template must be positive and finite")
    exponent = int(template_decimal.as_tuple().exponent)
    quantum = Decimal(1).scaleb(exponent) if exponent < 0 else Decimal("0.00000001")
    return format(value.quantize(quantum), "f").rstrip("0").rstrip(".")


def parse_symbols() -> tuple[str, ...]:
    raw = os.environ.get("LATTICE_TESTNET_SYMBOLS")
    if raw is None:
        return DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS
    pieces = [piece.strip().upper() for piece in raw.split(",")]
    if not pieces or any(not piece for piece in pieces):
        raise ValueError("LATTICE_TESTNET_SYMBOLS must contain non-empty symbols")
    result = tuple(dict.fromkeys(pieces))
    if not result:
        raise ValueError("LATTICE_TESTNET_SYMBOLS must not be empty")
    return result


def parse_entry_quantity_map() -> dict[str, str]:
    raw = os.environ.get("LATTICE_TESTNET_ENTRY_QTY_MAP", "")
    if not raw.strip():
        return {}
    result: dict[str, str] = {}
    for item in raw.split(","):
        if "=" not in item:
            raise ValueError("LATTICE_TESTNET_ENTRY_QTY_MAP entries must be SYMBOL=QTY")
        symbol, quantity = (part.strip().upper() for part in item.split("=", 1))
        if not symbol:
            raise ValueError("quantity map symbol must not be empty")
        if symbol in result:
            raise ValueError(f"duplicate quantity map symbol: {symbol}")
        result[symbol] = _positive_decimal(quantity, f"quantity for {symbol}")
    return result


def quantities_for_symbols(symbols: tuple[str, ...]) -> dict[str, str]:
    mapped = parse_entry_quantity_map()
    return {symbol: mapped.get(symbol, DEFAULT_DEVELOPMENT_FIXTURE_QUANTITIES.get(symbol, DEFAULT_ENTRY_QUANTITY)) for symbol in symbols}


def startup_admission_quantities(
    symbols: tuple[str, ...], metadata: dict[str, dict[str, object]], prices: dict[str, object],
    account: dict[str, object], risk: dict[str, object],
) -> dict[str, object]:
    """Resolve fixed runner quantities through the receipt-only startup gate."""
    desired = quantities_for_symbols(symbols)
    return plan_startup_admission(
        metadata=metadata, requested=symbols, desired_quantities=desired,
        prices=prices, account=account, risk=risk,
    )


def load_credentials() -> tuple[str, str]:
    values: dict[str, str] = {}
    for line in CREDENTIALS.read_text().splitlines():
        item = line.strip()
        if item and not item.startswith("#") and "=" in item:
            key, value = item.split("=", 1)
            values[key] = value.strip().strip('"').strip("'")
    key, secret = values.get("BINANCE_API_KEY", ""), values.get("BINANCE_API_SECRET", "")
    if not key or not secret:
        raise RuntimeError("protected Binance credentials are incomplete")
    return key, secret


def signed_request(method: str, path: str, key: str, secret: str, params: dict[str, object] | None = None) -> object:
    params = {**(params or {}), "timestamp": int(time.time() * 1000), "recvWindow": 5_000}
    query = urllib.parse.urlencode(params)
    params["signature"] = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(BASE_URL + path + "?" + urllib.parse.urlencode(params), headers={"X-MBX-APIKEY": key}, method=method)
    with safe_urlopen(
        request,
        timeout=20,
        category=f"signed:{method}:{path}",
    ) as response:
        return json.loads(response.read().decode())


def signed_get(path: str, key: str, secret: str) -> object:
    return signed_request("GET", path, key, secret)


_READBACK_COORDINATOR = SharedReadbackCoordinator(
    PROJECT_ROOT / "evidence" / "binance-readback-cache.json", ttl_seconds=0.25
)


def coordinated_signed_get(path: str, key: str, secret: str, *, fresh: bool = False) -> object:
    cache_key = f"{ACCOUNT_ID}:{path}"
    if fresh:
        _READBACK_COORDINATOR.invalidate(cache_key)
    return _READBACK_COORDINATOR.get(cache_key, lambda: signed_get(path, key, secret))


def remote_state_readback(key: str, secret: str) -> dict[str, object]:
    """Read remote orders/positions through the shared readback coordinator."""
    orders = cast(list[dict[str, Any]], coordinated_signed_get("/fapi/v1/openOrders", key, secret))
    positions = cast(list[dict[str, Any]], coordinated_signed_get("/fapi/v2/positionRisk", key, secret))
    nonzero = sum(1 for position in positions if Decimal(str(position.get("positionAmt", "0"))) != 0)
    return {
        "open_orders": len(orders),
        "nonzero_positions": nonzero,
        "remote_state_nonempty": bool(orders or nonzero),
    }


def classify_observed_cohort(
    states: list[dict[str, object]],
    *,
    configured_symbols: int,
    configured_symbol_names: tuple[str, ...] | None = None,
) -> dict[str, object]:
    """Keep incomplete or mixed venue observations out of attribution PASS."""
    valid = [
        state for state in states
        if state.get("entry") == "filled_maker"
        and state.get("flatten") == "reduce_only_taker"
        and state.get("terminal") == "flat"
        and state.get("fixture_conformance") is True
    ]
    complete = len(valid) == configured_symbols and configured_symbols > 0
    if configured_symbol_names is not None:
        observed_symbols = [str(state.get("symbol", "")) for state in valid]
        complete = complete and len(set(observed_symbols)) == configured_symbols
        complete = complete and set(observed_symbols) == set(configured_symbol_names)
    return {
        "status": "ATTRIBUTION_OBSERVATION_COHORT" if complete else "PARTIAL_COHORT_OBSERVATION_ONLY",
        "valid_attribution_samples": len(valid),
        "configured_symbols": configured_symbols,
        "fixture_conformance": complete,
        "profitability_claim": "NONE",
    }


def observed_symbol_state(state: object, *, configured_quantity: str, reconnect_mode: str) -> dict[str, object]:
    """Classify venue-observed lifecycle state without upgrading mixed cohorts."""
    actual_entry = float(getattr(state, "entry_quantity", 0.0))
    configured = float(configured_quantity)
    entry_terminal = bool(getattr(state, "entry_terminal", False))
    flatten_quantity = float(getattr(state, "flatten_quantity", 0.0))
    flatten_orders = getattr(state, "flatten_orders", {}) or {}
    tracker = getattr(state, "tracker", None)
    is_flat = bool(tracker is not None and tracker.is_flat())
    if actual_entry > 0:
        entry = "filled_maker"
    elif entry_terminal:
        entry = "timeout_canceled"
    else:
        entry = "pending"
    reduce_only = all(bool(getattr(order, "is_reduce_only", False)) for order in flatten_orders.values())
    if flatten_quantity > 0 and reduce_only:
        flatten = "reduce_only_taker"
    elif flatten_quantity > 0:
        flatten = "flatten_nonconforming"
    else:
        flatten = "none"
    if entry == "timeout_canceled" and actual_entry == 0:
        terminal = "canceled"
    elif is_flat:
        terminal = "flat"
    else:
        terminal = "residual"
    return {
        "entry": entry,
        "actual_filled_quantity": actual_entry,
        "flatten": flatten,
        "flatten_filled_quantity": flatten_quantity,
        "terminal": terminal,
        "reconnect_mode": reconnect_mode,
        "active_position_during_reconnect": bool(actual_entry > 0 and getattr(state, "reconnect_requests", 0) > 0),
        "fixture_conformance": actual_entry <= configured and (flatten_quantity <= actual_entry),
        "errors": list(getattr(state, "errors", []) or []),
    }


def position_mode_from_remote_response(mode: object) -> str:
    """Convert Binance dualSidePosition readback into an explicit mode."""
    if not isinstance(mode, dict) or not isinstance(mode.get("dualSidePosition"), bool):
        raise RuntimeError("remote position mode response is malformed")
    return "HEDGE" if mode["dualSidePosition"] else "NETTING"


def public_exchange_info() -> dict[str, Any]:
    request = urllib.request.Request(
        BASE_URL + "/fapi/v1/exchangeInfo",
        headers={"User-Agent": "Project-Lattice-readonly-preflight/1.0"},
    )
    with safe_urlopen(
        request,
        timeout=20,
        category="public:GET:/fapi/v1/exchangeInfo",
    ) as response:
        return cast(dict[str, Any], json.loads(response.read().decode()))


def metadata_valid_for_symbols(exchange_info: object, symbols: tuple[str, ...]) -> bool:
    if not isinstance(exchange_info, dict) or not symbols:
        return False
    rows = exchange_info.get("symbols")
    if not isinstance(rows, list):
        return False
    by_symbol = [row for row in rows if isinstance(row, dict) and row.get("symbol") in symbols]
    if len(by_symbol) != len(symbols):
        return False
    return all(
        row.get("status") == "TRADING"
        and row.get("contractType") in ("PERPETUAL", "TRADIFI_PERPETUAL")
        and row.get("quoteAsset") == "USDT"
        and isinstance(row.get("pricePrecision"), int)
        and isinstance(row.get("quantityPrecision"), int)
        for row in by_symbol
    )


def preflight(
    key: str,
    secret: str,
    symbols: tuple[str, ...] | None = None,
) -> dict[str, object]:
    account = cast(dict[str, Any], signed_get("/fapi/v2/account", key, secret))
    orders = cast(list[dict[str, Any]], signed_get("/fapi/v1/openOrders", key, secret))
    positions = cast(list[dict[str, Any]], signed_get("/fapi/v2/positionRisk", key, secret))
    mode = cast(dict[str, Any], signed_get("/fapi/v1/positionSide/dual", key, secret))
    position_mode = position_mode_from_remote_response(mode)
    if orders or any(Decimal(str(p.get("positionAmt", "0"))) != 0 for p in positions):
        raise RuntimeError("remote state is not empty; refusing order-enabled start")
    if position_mode != "HEDGE":
        raise RuntimeError("remote position mode is not Hedge Mode")
    if account.get("canTrade") is not True:
        raise RuntimeError("remote account cannot trade")
    metadata_valid = metadata_valid_for_symbols(
        public_exchange_info(), symbols or DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS
    )
    try:
        native_status = evaluate_native_testnet_preflight(
            "TESTNET",
            account["canTrade"],
            "HEDGE",
            position_mode,
            True,
            len(orders),
            sum(1 for p in positions if Decimal(str(p.get("positionAmt", "0"))) != 0),
            metadata_valid,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError("native Testnet preflight rejected remote snapshot") from error
    if native_status != "allowed":
        raise RuntimeError(f"native Testnet preflight rejected: {native_status}")
    return {
        "account": account,
        "orders": orders,
        "positions": positions,
        "mode": mode,
        "position_mode": position_mode,
        "metadata_valid": metadata_valid,
    }


def cleanup_remote(
    key: str,
    secret: str,
    lifecycle_id: str | None = None,
    owner_token: str | None = None,
    receipt: object = None,
) -> dict[str, object]:
    lifecycle_id = lifecycle_id or ""
    owner_token = owner_token or ""
    authorization = cleanup_scope(lifecycle_id, owner_token, receipt)
    if not authorization["cleanup_authorized"]:
        return {**authorization, "lifecycle_id": lifecycle_id, "owner_token": owner_token,
                "canceled_open_orders": 0, "remaining_open_orders": None,
                "nonzero_positions": None}
    open_orders = cast(list[dict[str, Any]], coordinated_signed_get("/fapi/v1/openOrders", key, secret, fresh=True))
    owned_orders = [order for order in open_orders if order_matches_scope(order, lifecycle_id, owner_token)]
    for order in owned_orders:
        signed_request("DELETE", "/fapi/v1/order", key, secret, {"symbol": order["symbol"], "orderId": order["orderId"]})
    remaining = cast(list[dict[str, Any]], coordinated_signed_get("/fapi/v1/openOrders", key, secret, fresh=True))
    remaining_owned = [order for order in remaining if order_matches_scope(order, lifecycle_id, owner_token)]
    positions = cast(list[dict[str, Any]], coordinated_signed_get("/fapi/v2/positionRisk", key, secret, fresh=True))
    nonzero = [p for p in positions if Decimal(str(p.get("positionAmt", "0"))) != 0]
    return {**authorization, "lifecycle_id": lifecycle_id, "owner_token": owner_token,
            "canceled_open_orders": len(owned_orders), "remaining_open_orders": len(remaining_owned),
            "foreign_open_orders": len(remaining) - len(remaining_owned), "nonzero_positions": len(nonzero),
            "remote_terminal_clean": not remaining_owned and not nonzero}


def request_terminal_shutdown(strategy: Strategy, reason: str) -> None:
    """Stop the LiveNode, not only the strategy, after a terminal receipt."""
    strategy.shutdown_system(reason)


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ("symbols", "quantities")

    def __new__(cls, *args: object, **kwargs: object):
        kwargs.pop("symbols", None)
        kwargs.pop("quantities", None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, symbols: tuple[str, ...], quantities: dict[str, str], **_kwargs: object) -> None:
        super().__init__()
        self.symbols = symbols
        self.quantities = quantities


@dataclass
class SymbolState:
    symbol: str
    instrument_id: InstrumentId
    quantity: str
    order: object | None = None
    flatten_orders: dict[object, object] | None = None
    tracker: object | None = None
    quote_ticks: int = 0
    errors: list[str] | None = None

    def __post_init__(self) -> None:
        self.flatten_orders = {}
        self.tracker = RustFlattenTracker(float(self.quantity))
        self.errors = []
        self.pending_flatten_quantity = 0.0
        self.entry_fill_quote_ticks = None
        self.last_mid_price = None
        self.entry_reference_mid = None
        self.horizon_reference_mid = None
        self.entry_notional = 0.0
        self.entry_quantity = 0.0
        self.entry_fee = 0.0
        self.flatten_notional = 0.0
        self.flatten_quantity = 0.0
        self.flatten_fee = 0.0
        self.submitted_quote_ticks = None
        self.entry_terminal = False
        self.entry_cancel_requested = False
        self.remote_readbacks: list[dict[str, object]] = []


class FormalMultiSymbolStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        symbols = tuple(config.symbols)
        quantities = dict(config.quantities)
        self.states = {
            symbol: SymbolState(symbol, InstrumentId.from_str(f"{symbol}-PERP.BINANCE"), quantities[symbol])
            for symbol in symbols
        }
        self.reconnect_requested = False
        self.reconnect_requests = 0
        self.lifecycle_id, self.owner_token = cleanup_identity()

    def on_start(self) -> None:
        for state in self.states.values():
            self.subscribe_quotes(state.instrument_id)

    def on_quote(self, quote) -> None:
        state = next((item for item in self.states.values() if item.instrument_id == quote.instrument_id), None)
        if state is None:
            return
        state.quote_ticks += 1
        state.last_mid_price = entry_mid_price(quote)
        if (
            state.order is not None
            and state.entry_quantity == 0
            and not state.entry_terminal
            and state.submitted_quote_ticks is not None
            and entry_order_expired(state.quote_ticks, state.submitted_quote_ticks, entry_order_timeout_quotes())
        ):
            self.cancel_order(state.order.client_order_id)
            state.entry_terminal = True
            state.errors.append("entry_timeout")
            if all_symbol_entries_terminal(list(self.states.values())):
                request_terminal_shutdown(self, "all configured testnet entries terminal")
            return
        if (
            state.pending_flatten_quantity > 0
            and state.entry_fill_quote_ticks is not None
            and state.quote_ticks - state.entry_fill_quote_ticks >= flatten_delay_quotes()
        ):
            self._submit_flatten(state)
        if all_symbol_entries_terminal(list(self.states.values())):
            request_terminal_shutdown(self, "all configured testnet entries and positions terminal")
            return
        should_request_initial = (
            not self.reconnect_requested
            and os.environ.get("LATTICE_TESTNET_REQUEST_RECONNECT") == "1"
            and state.quote_ticks >= 20
        )
        should_request_repeat = (
            self.reconnect_requested
            and self.reconnect_requests < reconnect_count()
            and state.quote_ticks >= 100 * (self.reconnect_requests + 1)
        )
        if should_request_initial or should_request_repeat:
            self.reconnect_socket(ClientId.from_str("BINANCE"), reconnect_endpoint())
            self.reconnect_requested = True
            self.reconnect_requests += 1
        if state.order is not None:
            return
        if state.entry_terminal:
            return
        try:
            state.order = self.order_factory.limit(
                instrument_id=state.instrument_id,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str(state.quantity),
                price=entry_price_for_symbol(state.symbol, quote),
                time_in_force=TimeInForce.GTC,
                post_only=True,
                reduce_only=False,
                client_order_id=ClientOrderId.from_str(
                        client_order_id_for(self.lifecycle_id, self.owner_token, state.symbol)
                    ),
            )
            self.submit_order(state.order)
            state.submitted_quote_ticks = state.quote_ticks
        except Exception as error:
            state.errors.append(f"submit:{type(error).__name__}:{error}")

    def on_order_accepted(self, event) -> None:
        state = self._state_for_order(event.client_order_id)
        if state is None or state.flatten_orders and event.client_order_id in state.flatten_orders:
            return
        # Accepted callbacks stay local-only; phase/terminal orchestration owns REST readback.
        return

    def on_order_rejected(self, event) -> None:
        state = self._state_for_order(event.client_order_id)
        if state is None:
            return
        if state.entry_quantity == 0:
            state.entry_terminal = True
            state.errors.append(f"entry_rejected:{event.reason}")
            if all_symbol_entries_terminal(list(self.states.values())):
                request_terminal_shutdown(self, "all configured testnet entries terminal")

    def _finalize_entry_terminal(self, event) -> None:
        state = self._state_for_order(event.client_order_id)
        if state is None or state.entry_terminal:
            return
        if state.entry_quantity <= 0:
            state.entry_terminal = True
        else:
            try:
                state.tracker.finalize_entry()
            except Exception as error:
                state.errors.append(f"entry_finalize:{type(error).__name__}:{error}")
                request_terminal_shutdown(self, "invalid partial entry terminal state")
                return
            state.entry_terminal = True
        if state.entry_quantity > 0 and state.pending_flatten_quantity > 0:
            self._submit_flatten(state)
        if all_symbol_entries_terminal(list(self.states.values())):
            request_terminal_shutdown(self, "all configured testnet entries and positions terminal")

    def on_order_canceled(self, event) -> None:
        self._finalize_entry_terminal(event)

    def on_order_expired(self, event) -> None:
        self._finalize_entry_terminal(event)

    def _state_for_order(self, client_order_id):
        for state in self.states.values():
            if state.order is not None and client_order_id == state.order.client_order_id:
                return state
            if state.flatten_orders and client_order_id in state.flatten_orders:
                return state
        return None

    def on_order_filled(self, event) -> None:
        state = self._state_for_order(event.client_order_id)
        if state is None:
            return
        if state.order is not None and event.client_order_id == state.order.client_order_id:
            try:
                fill = execution_fill_fields(event)
            except ValueError as error:
                state.errors.append(f"entry_fill:{error}")
                request_terminal_shutdown(self, "invalid entry fill event")
                return
            uncovered = state.tracker.record_entry_fill(float(event.last_qty))
            state.entry_notional += fill["price"] * fill["quantity"]
            state.entry_quantity += fill["quantity"]
            state.entry_fee += fill["fee"]
            if state.entry_reference_mid is None:
                state.entry_reference_mid = state.last_mid_price
            if (
                os.environ.get("LATTICE_TESTNET_RECONNECT_AFTER_ENTRY") == "1"
                and not self.reconnect_requested
            ):
                self.reconnect_socket(ClientId.from_str("BINANCE"), reconnect_endpoint())
                self.reconnect_requested = True
                self.reconnect_requests += 1
            if uncovered is not None:
                state.pending_flatten_quantity = uncovered
                state.entry_fill_quote_ticks = state.quote_ticks
                if flatten_delay_quotes() == 0:
                    self._submit_flatten(state)
        else:
            try:
                fill = execution_fill_fields(event)
            except ValueError as error:
                state.errors.append(f"flatten_fill:{error}")
                request_terminal_shutdown(self, "invalid flatten fill event")
                return
            state.flatten_notional += fill["price"] * fill["quantity"]
            state.flatten_quantity += fill["quantity"]
            state.flatten_fee += fill["fee"]
            state.tracker.record_flatten_fill(float(event.last_qty))
            if (
                state.tracker.is_flat()
                and all(item.tracker.is_flat() for item in self.states.values())
                and (
                    self.reconnect_requests >= reconnect_count()
                    or not (
                        os.environ.get("LATTICE_TESTNET_REQUEST_RECONNECT") == "1"
                        or os.environ.get("LATTICE_TESTNET_RECONNECT_AFTER_ENTRY") == "1"
                    )
                )
            ):
                request_terminal_shutdown(self, "all configured testnet positions flat")

    def _submit_flatten(self, state: SymbolState) -> None:
        quantity = state.pending_flatten_quantity
        if quantity <= 0:
            return
        entry_active = state.order is not None and state.order.status in {
            OrderStatus.SUBMITTED,
            OrderStatus.ACCEPTED,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.PENDING_UPDATE,
        }
        if flatten_waits_for_entry_terminal(
            entry_active=entry_active,
            entry_terminal=state.entry_terminal,
        ):
            if not state.entry_cancel_requested:
                self.cancel_order(state.order.client_order_id)
                state.entry_cancel_requested = True
            return
        state.horizon_reference_mid = state.last_mid_price
        state.tracker.submit_flatten(quantity)
        flatten = self.order_factory.market(
            instrument_id=state.instrument_id,
            order_side=OrderSide.SELL,
            quantity=Quantity.from_str(format_order_quantity(quantity, state.quantity)),
            reduce_only=True,
            client_order_id=ClientOrderId.from_str(
                f"lc-{self.lifecycle_id}-{self.owner_token}-F{state.symbol[:3]}"
            ),
        )
        state.flatten_orders[flatten.client_order_id] = flatten
        state.pending_flatten_quantity = 0.0
        self.submit_order(flatten)

    def on_stop(self) -> None:
        active = {OrderStatus.SUBMITTED, OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.PENDING_UPDATE}
        for state in self.states.values():
            for order in ([state.order] if state.order is not None else []) + list(state.flatten_orders.values()):
                if order.status in active:
                    self.cancel_order(order.client_order_id)
        states = {}
        for state in self.states.values():
            attribution = None
            if state.entry_quantity > 0 and state.flatten_quantity > 0 and state.entry_reference_mid and state.horizon_reference_mid:
                attribution = summarize_attribution([{
                    "instrument": state.symbol,
                    "side": "BUY",
                    "entry_mid": state.entry_reference_mid,
                    "horizon_mid": state.horizon_reference_mid,
                    "entry_execution_price": state.entry_notional / state.entry_quantity,
                    "flatten_execution_price": state.flatten_notional / state.flatten_quantity,
                    "quantity": min(state.entry_quantity, state.flatten_quantity),
                    "entry_fee": state.entry_fee,
                    "flatten_fee": state.flatten_fee,
                }])
            states[state.symbol] = {"quote_ticks": state.quote_ticks, "observed_state": observed_symbol_state(state, configured_quantity=state.quantity, reconnect_mode=reconnect_endpoint()), "normal_post_only": None if state.order is None else bool(state.order.is_post_only), "normal_reduce_only": None if state.order is None else bool(state.order.is_reduce_only), "flatten_reduce_only": [bool(o.is_reduce_only) for o in state.flatten_orders.values()], "entry_reference_mid": state.entry_reference_mid, "horizon_reference_mid": state.horizon_reference_mid, "remote_readbacks": state.remote_readbacks, "attribution": attribution, "errors": state.errors}
        cohort = classify_observed_cohort(
            [{**state_data["observed_state"], "symbol": symbol} for symbol, state_data in states.items()],
            configured_symbols=len(states),
            configured_symbol_names=tuple(self.states),
        )
        print({"phase": "L10.11 formal NT rc4 Binance Futures TESTNET multisymbol", "symbols": list(self.states), "cohort": cohort, "states": states}, flush=True)


def build_node(key: str, secret: str) -> LiveNode:
    return (LiveNode.builder("LATTICE-TESTNET-001", TRADER_ID, Environment.LIVE)
        .with_reconciliation(reconciliation=True)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=False))
        .add_data_client(None, BinanceDataClientFactory(), BinanceDataClientConfig(product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET, api_key=key, api_secret=secret))
        .add_exec_client(None, BinanceExecutionClientFactory(), BinanceExecutionClientConfig(account_id=ACCOUNT_ID, product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.TESTNET, api_key=key, api_secret=secret, oms_type=OmsType.HEDGING, use_position_ids=True, use_ws_trading=True))
        .build())


def cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Controlled Binance Futures TESTNET multisymbol lifecycle runner (order-enabled)."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--preflight-only",
        action="store_true",
        help="perform signed read-only preflight and exit without creating a LiveNode or orders",
    )
    group.add_argument(
        "--cleanup-only",
        action="store_true",
        help="cancel remote open orders, verify positions, and exit without creating a LiveNode",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = cli_parser().parse_args(argv)
    if args.preflight_only and args.cleanup_only:
        raise SystemExit("--preflight-only and --cleanup-only are mutually exclusive")
    symbols = parse_symbols()
    quantities = quantities_for_symbols(symbols)
    key, secret = load_credentials()
    lifecycle_id, owner_token = cleanup_identity()
    lease = {"lifecycle_id": lifecycle_id, "owner_token": owner_token, "lease_valid": True}
    if args.cleanup_only:
        print(json.dumps({**cleanup_remote(key, secret, lifecycle_id, owner_token, lease), "request_budget": DEFAULT_REQUEST_BUDGET.snapshot()}, sort_keys=True), flush=True)
        return 0
    preflight_result = cast(dict[str, Any], preflight(key, secret, symbols))
    if args.preflight_only:
        print(json.dumps({
            "remote_open_orders": len(preflight_result["orders"]),
            "remote_nonzero_positions": sum(1 for p in preflight_result["positions"] if Decimal(str(p.get("positionAmt", "0"))) != 0),
            "position_mode": preflight_result["position_mode"],
            "hedge_mode": preflight_result["mode"].get("dualSidePosition"),
            "can_trade": preflight_result["account"].get("canTrade"),
            "request_budget": DEFAULT_REQUEST_BUDGET.snapshot(),
            "status": "PASS",
        }, sort_keys=True), flush=True)
        return 0
    node = build_node(key, secret)
    node.add_strategy(FormalMultiSymbolStrategy(Config(symbols=symbols, quantities=quantities)))
    try:
        node.run()
    finally:
        print({"phase": "L10.11 remote terminal cleanup", **cleanup_remote(key, secret, lifecycle_id, owner_token, lease), "request_budget": DEFAULT_REQUEST_BUDGET.snapshot()}, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
