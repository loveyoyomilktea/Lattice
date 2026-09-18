from __future__ import annotations

from decimal import Decimal, InvalidOperation
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from typing import Any


@dataclass
class RuntimeInstrumentState:
    lifecycle: str = "active"
    signal_sequence: int = 0
    quote_sequence: int = 0
    owned_open_orders: int = 0
    nonzero_positions: int = 0
    reconciled: bool = False


@dataclass(frozen=True)
class PortfolioRiskController:
    """Fail-closed dynamic portfolio risk controller for the Python boundary."""
    gross_budget: float
    net_budget: float
    pending_budget: float
    volatility_budget: float
    concentration_limit: float
    liquidity_fraction: float
    available_margin: float

    def evaluate(self, inputs: list[dict[str, object]]) -> dict[str, object]:
        budgets = (self.gross_budget, self.net_budget, self.pending_budget,
                   self.volatility_budget, self.available_margin)
        if not inputs or any(not isinstance(v, (int, float)) or not float(v) > 0 or not float(v) == float(v) for v in budgets):
            raise ValueError("risk configuration is invalid")
        if not 0 < self.concentration_limit <= 1 or not 0 < self.liquidity_fraction <= 1:
            raise ValueError("risk configuration is invalid")
        gross = net = pending = volatility = correlation = 0.0
        concentration = 0.0
        symbol_budgets = {}
        normalized = []
        for row in inputs:
            required = ("symbol", "position", "pending_buy", "pending_sell", "candidate", "is_buy", "mark", "liquidity", "volatility", "margin_rate", "correlation_weight")
            if any(key not in row for key in required):
                raise ValueError("risk input is incomplete")
            vals = [row[k] for k in required[1:] if k != "is_buy"]
            if any(not isinstance(v, (int, float)) or not float(v) == float(v) for v in vals):
                raise ValueError("risk input is invalid")
            mark = float(row["mark"])
            candidate = float(row["candidate"])
            if not isinstance(row["symbol"], str) or not row["symbol"] or mark <= 0 or candidate <= 0 or float(row["pending_buy"]) < 0 or float(row["pending_sell"]) < 0 or float(row["liquidity"]) <= 0 or float(row["volatility"]) < 0 or float(row["margin_rate"]) <= 0 or not 0 <= float(row["correlation_weight"]) <= 1:
                raise ValueError("risk input is invalid")
            signed = candidate if row["is_buy"] else -candidate
            position = float(row["position"]) + float(row["pending_buy"]) - float(row["pending_sell"]) + signed
            g = (abs(float(row["position"])) + float(row["pending_buy"]) + float(row["pending_sell"]) + candidate) * mark
            p = (float(row["pending_buy"]) + float(row["pending_sell"]) + candidate) * mark
            budget = min(float(row["liquidity"]) * self.liquidity_fraction, self.gross_budget * self.concentration_limit, self.available_margin / float(row["margin_rate"]))
            if budget <= 0:
                raise ValueError("risk budget is invalid")
            gross += g; net += position * mark; pending += p; volatility += g * float(row["volatility"]); correlation += g * float(row["correlation_weight"]); concentration = max(concentration, g / budget); symbol_budgets[row["symbol"]] = budget
            normalized.append(dict(row))
        utilization = {"gross": gross / self.gross_budget, "net": abs(net) / self.net_budget, "pending": pending / self.pending_budget, "correlation": correlation / self.gross_budget, "concentration": concentration, "volatility": volatility / self.volatility_budget}
        checks = (("gross_exceeded", utilization["gross"]), ("net_exceeded", utilization["net"]), ("pending_exceeded", utilization["pending"]), ("correlation_exceeded", utilization["correlation"]), ("concentration_exceeded", utilization["concentration"]), ("volatility_exceeded", utilization["volatility"]))
        decision = next((name for name, value in checks if value > 1.0), "allowed")
        return {"decision": decision, "gross_notional": gross, "net_notional": net, "pending_notional": pending, "volatility_notional": volatility, "utilization": utilization, "symbol_budgets": symbol_budgets, "inputs": normalized}

    def quote_permission(self, row: dict[str, object], *, post_only: bool,
                         reduce_only: bool, stationary_glft_overlay: float | None = None) -> dict[str, object]:
        """Return a deterministic local admission decision without changing A&S."""
        if not post_only or (not reduce_only and stationary_glft_overlay is not None and not isinstance(stationary_glft_overlay, (int, float))):
            reason = "non_maker"
            allowed = False
            risk = None
        else:
            risk = self.evaluate([row])
            before = float(row["position"]) + float(row["pending_buy"]) - float(row["pending_sell"])
            signed = float(row["candidate"]) if row["is_buy"] else -float(row["candidate"])
            reducing = before != 0 and abs(before + signed) < abs(before)
            if reduce_only and reducing:
                reason, allowed = "reduce_only_allowed", True
            else:
                reason, allowed = risk["decision"], risk["decision"] == "allowed"
        payload = {"version": 1, "symbol": row.get("symbol"), "candidate": row.get("candidate"), "is_buy": row.get("is_buy"), "post_only": post_only, "reduce_only": reduce_only, "reason": reason, "stationary_glft_applied": stationary_glft_overlay is not None}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return {"allowed": allowed, "reason": reason, "risk": risk, "stationary_glft_applied": stationary_glft_overlay is not None, "receipt_hash": digest}


def _decimal(value: object, label: str) -> float:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"metadata {label} is invalid") from error
    if not parsed.is_finite() or parsed <= 0:
        raise ValueError(f"metadata {label} must be positive and finite")
    return float(parsed)


def _instrument_metadata(row: dict[str, Any]) -> dict[str, object]:
    required = ("status", "contractType", "quoteAsset", "pricePrecision", "quantityPrecision", "filters")
    if any(key not in row for key in required):
        raise ValueError("metadata fields are incomplete")
    if row["status"] != "TRADING":
        raise ValueError(f"status {row['status']} is not TRADING")
    if row["contractType"] != "PERPETUAL" or row["quoteAsset"] != "USDT":
        raise ValueError("metadata contract or quote asset is unsupported")
    if not isinstance(row["pricePrecision"], int) or not isinstance(row["quantityPrecision"], int):
        raise ValueError("metadata precision is invalid")
    filters = row["filters"]
    if not isinstance(filters, list):
        raise ValueError("metadata filters are invalid")
    by_type = {item.get("filterType"): item for item in filters if isinstance(item, dict)}
    if "PRICE_FILTER" not in by_type:
        raise ValueError("metadata PRICE_FILTER is missing")
    if "LOT_SIZE" not in by_type:
        raise ValueError("metadata LOT_SIZE is missing")
    price_filter = by_type["PRICE_FILTER"]
    lot_filter = by_type["LOT_SIZE"]
    return {
        "status": row["status"],
        "contract_type": row["contractType"],
        "quote_asset": row["quoteAsset"],
        "price_precision": row["pricePrecision"],
        "quantity_precision": row["quantityPrecision"],
        "tick_size": _decimal(price_filter.get("tickSize"), "tickSize"),
        "step_size": _decimal(lot_filter.get("stepSize"), "stepSize"),
        "min_quantity": _decimal(lot_filter.get("minQty"), "minQty"),
    }


def resolve_runtime_universe(exchange_info: dict[str, Any], *, requested: tuple[str, ...] | list[str]) -> dict[str, object]:
    if not isinstance(exchange_info, dict) or not isinstance(exchange_info.get("symbols"), list):
        raise ValueError("metadata response is invalid")
    requested_tuple = tuple(requested)
    if not requested_tuple or any(not isinstance(symbol, str) or not symbol for symbol in requested_tuple):
        raise ValueError("requested symbols are invalid")
    if len(set(requested_tuple)) != len(requested_tuple):
        raise ValueError("requested symbols must be unique")
    rows = [row for row in exchange_info["symbols"] if isinstance(row, dict) and row.get("symbol") in requested_tuple]
    grouped: dict[str, list[dict[str, Any]]] = {symbol: [] for symbol in requested_tuple}
    for row in rows:
        grouped[str(row["symbol"])].append(row)
    metadata: dict[str, dict[str, object]] = {}
    rejected: dict[str, str] = {}
    for symbol in requested_tuple:
        matches = grouped[symbol]
        if len(matches) != 1:
            raise ValueError(f"metadata match count for {symbol} is {len(matches)}")
        try:
            metadata[symbol] = _instrument_metadata(matches[0])
        except ValueError as error:
            message = str(error)
            if message.startswith("status ") or "contract or quote asset" in message:
                rejected[symbol] = message
            else:
                raise
    selected = tuple(symbol for symbol in requested_tuple if symbol in metadata)
    return {
        "requested": requested_tuple,
        "symbols": selected,
        "metadata": metadata,
        "rejected": rejected,
        "state_symbols": selected,
        "atomic": True,
    }


class RuntimeUniverse:
    """Runtime hot-universe boundary with atomic changes and isolated state."""

    def __init__(self, metadata: dict[str, dict[str, object]], symbols: tuple[str, ...]):
        if not symbols or len(set(symbols)) != len(symbols):
            raise ValueError("symbols must be non-empty and unique")
        if any(symbol not in metadata for symbol in symbols):
            raise ValueError("active symbols must exist in metadata")
        self.metadata = deepcopy(metadata)
        self._symbols = tuple(symbols)
        self._states = {symbol: RuntimeInstrumentState() for symbol in self._symbols}

    @classmethod
    def from_metadata(
        cls, exchange_info: dict[str, Any], *, requested: tuple[str, ...] | list[str]
    ) -> "RuntimeUniverse":
        resolved = resolve_runtime_universe(exchange_info, requested=requested)
        symbols = tuple(resolved["symbols"])
        available = {}
        for row in exchange_info["symbols"]:
            if isinstance(row, dict) and row.get("symbol") not in available:
                symbol = row.get("symbol")
                if isinstance(symbol, str) and symbol:
                    try:
                        available[symbol] = _instrument_metadata(row)
                    except ValueError:
                        pass
        return cls(available, symbols)

    @property
    def symbols(self) -> tuple[str, ...]:
        return self._symbols

    def state_for(self, symbol: str) -> RuntimeInstrumentState:
        if symbol not in self._states:
            raise KeyError(symbol)
        return self._states[symbol]

    def snapshot(self) -> tuple[tuple[str, ...], dict[str, dict[str, object]], dict[str, RuntimeInstrumentState]]:
        return self._symbols, deepcopy(self.metadata), deepcopy(self._states)

    def refresh_metadata(self, exchange_info: dict[str, Any]) -> tuple[bool, str]:
        """Atomically refresh venue metadata while preserving existing runtime state."""
        try:
            rows = exchange_info.get("symbols") if isinstance(exchange_info, dict) else None
            if not isinstance(rows, list):
                return False, "metadata_invalid"
            parsed: dict[str, dict[str, object]] = {}
            active_symbols = set(self._symbols)
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("symbol"), str):
                    continue
                symbol = row["symbol"]
                if symbol not in active_symbols:
                    continue
                if symbol in parsed:
                    return False, "metadata_invalid"
                parsed[symbol] = _instrument_metadata(row)
            if any(symbol not in parsed for symbol in self._symbols):
                return False, "metadata_missing_active"
        except (AttributeError, TypeError, ValueError):
            return False, "metadata_invalid"
        self.metadata = {symbol: parsed[symbol] for symbol in self._symbols}
        return True, "refreshed"

    def reconcile(self, symbol: str, *, owned_open_orders: int, nonzero_positions: int) -> tuple[bool, str]:
        """Record terminal reconciliation only after both remote exposures are zero."""
        if symbol not in self._states:
            return False, "unknown_instrument"
        if owned_open_orders < 0 or nonzero_positions < 0:
            return False, "invalid_reconciliation"
        state = self._states[symbol]
        state.owned_open_orders = owned_open_orders
        state.nonzero_positions = nonzero_positions
        state.reconciled = owned_open_orders == 0 and nonzero_positions == 0
        if owned_open_orders:
            return False, "orders_remain"
        if nonzero_positions:
            return False, "position_remains"
        return True, "terminal_clean"

    def apply_hot_changes(self, changes: dict[str, str]) -> tuple[bool, str]:
        """Apply add, drain, or remove as one transaction; failed changes do not commit."""
        candidate_symbols = list(self._symbols)
        candidate_metadata = deepcopy(self.metadata)
        candidate_states = deepcopy(self._states)
        for symbol, action in changes.items():
            if not isinstance(symbol, str) or not symbol:
                return False, "unknown_instrument"
            if action == "add":
                if symbol in candidate_states:
                    return False, "already_exists"
                if symbol not in candidate_metadata:
                    return False, "unknown_instrument"
                candidate_symbols.append(symbol)
                candidate_states[symbol] = RuntimeInstrumentState()
            elif action == "drain":
                if symbol not in candidate_states:
                    return False, "unknown_instrument"
                candidate_states[symbol].reconciled = False
                candidate_states[symbol].lifecycle = "draining"
            elif action == "remove":
                if symbol not in candidate_states:
                    return False, "unknown_instrument"
                state = candidate_states[symbol]
                if state.lifecycle != "draining":
                    return False, "must_drain_before_removal"
                if state.owned_open_orders:
                    return False, "owned_orders_remain"
                if state.nonzero_positions:
                    return False, "nonzero_position_remains"
                if not state.reconciled:
                    return False, "reconciliation_required"
                candidate_symbols.remove(symbol)
                candidate_states.pop(symbol)
                candidate_metadata.pop(symbol)
            else:
                return False, "unknown_change"
        self._symbols = tuple(candidate_symbols)
        self.metadata = candidate_metadata
        self._states = candidate_states
        return True, "applied"
