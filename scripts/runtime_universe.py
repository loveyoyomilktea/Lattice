from __future__ import annotations

from decimal import Decimal, InvalidOperation
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from typing import Any, Mapping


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
    # Legacy runtime-universe fixtures predate notional filters.  Keep them
    # loadable for state/control-plane tests; startup admission rejects the
    # resulting zero bound before any symbol can become active.
    notional_filter = by_type.get("NOTIONAL") or by_type.get("MIN_NOTIONAL") or {}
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
        "min_notional": _decimal(notional_filter.get("minNotional", notional_filter.get("notional", "0.00000001")), "minNotional"),
        "max_notional": _decimal(notional_filter.get("maxNotional", "1e100"), "maxNotional"),
    }


def _floor_step(value: Decimal, step: Decimal) -> Decimal:
    return (value // step) * step


def _aligned(value: Decimal, quantum: Decimal) -> bool:
    return value % quantum == 0


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def parse_leverage_brackets(payload: object) -> dict[str, list[dict[str, str]]]:
    """Parse a Binance ``/fapi/v1/leverageBracket`` fixture without network IO.

    Binance has returned both ``bracket`` and ``brackets`` in examples.  The
    parser accepts either spelling, but rejects missing, duplicate, malformed,
    or non-finite values rather than silently weakening admission.
    """
    if not isinstance(payload, list) or not payload:
        raise ValueError("leverage bracket response is invalid")
    result: dict[str, list[dict[str, str]]] = {}
    for row in payload:
        if not isinstance(row, dict) or not isinstance(row.get("symbol"), str) or not row["symbol"]:
            raise ValueError("leverage bracket row is invalid")
        raw = row.get("brackets", row.get("bracket"))
        if not isinstance(raw, list) or not raw or row["symbol"] in result:
            raise ValueError("leverage bracket rows are invalid")
        parsed = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("leverage bracket item is invalid")
            try:
                floor = Decimal(str(item["notionalFloor"]))
                cap = Decimal(str(item["notionalCap"]))
                leverage = Decimal(str(item["initialLeverage"]))
            except (KeyError, InvalidOperation, ValueError) as error:
                raise ValueError("leverage bracket item is invalid") from error
            if any(not v.is_finite() or v < 0 for v in (floor, cap)) or not leverage.is_finite() or leverage <= 0 or cap <= floor:
                raise ValueError("leverage bracket bounds are invalid")
            parsed.append({
                "notional_floor": _decimal_text(floor),
                "max_notional": _decimal_text(cap),
                "initial_leverage": _decimal_text(leverage),
                "initial_margin_rate": _decimal_text(Decimal(1) / leverage),
            })
        parsed.sort(key=lambda item: Decimal(item["notional_floor"]))
        if Decimal(parsed[0]["notional_floor"]) != 0:
            raise ValueError("leverage brackets must start at zero")
        result[row["symbol"]] = parsed
    return result


def parse_account_available_margin(payload: object, *, asset: str = "USDT") -> str:
    """Extract available margin from Binance account or balance fixtures."""
    value: object | None = None
    if isinstance(payload, dict) and "availableBalance" in payload:
        value = payload["availableBalance"]
    elif isinstance(payload, dict) and isinstance(payload.get("assets"), list):
        rows = [row for row in payload["assets"] if isinstance(row, dict) and row.get("asset") == asset]
        if len(rows) == 1:
            value = rows[0].get("availableBalance")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("account available margin is invalid") from error
    if not parsed.is_finite() or parsed <= 0:
        raise ValueError("account available margin is invalid")
    return _decimal_text(parsed)


def admit_order(metadata: dict[str, object], brackets: list[Mapping[str, object]], *, price: object,
                quantity: object, available_margin: object) -> dict[str, object]:
    """Perform local, single-order Binance filter/bracket admission."""
    try:
        normalized = _instrument_metadata(metadata) if "filters" in metadata else metadata
        p, q, margin = (Decimal(str(v)) for v in (price, quantity, available_margin))
        step = Decimal(str(normalized["step_size"])); minimum = Decimal(str(normalized["min_quantity"]))
        min_notional = Decimal(str(normalized["min_notional"])); max_notional = Decimal(str(normalized["max_notional"]))
    except (KeyError, InvalidOperation, TypeError, ValueError) as error:
        return {"allowed": False, "reason": "invalid_order_admission_input", "error": str(error)}
    if any(not v.is_finite() or v <= 0 for v in (p, q, margin, step, minimum, min_notional, max_notional)):
        return {"allowed": False, "reason": "invalid_order_admission_input"}
    if not _aligned(q, step):
        return {"allowed": False, "reason": "quantity_not_aligned"}
    notional = p * q
    if q < minimum:
        return {"allowed": False, "reason": "quantity_below_min_qty"}
    if notional < min_notional:
        return {"allowed": False, "reason": "quantity_below_min_notional"}
    if notional > max_notional:
        return {"allowed": False, "reason": "quantity_above_max_notional"}
    try:
        bracket = next((b for b in brackets
                        if Decimal(str(b["notional_floor"])) <= notional <= Decimal(str(b["max_notional"]))), None)
        if bracket is None:
            return {"allowed": False, "reason": "notional_outside_leverage_brackets"}
        initial_margin = notional * Decimal(str(bracket["initial_margin_rate"]))
    except (KeyError, InvalidOperation, TypeError, ValueError):
        return {"allowed": False, "reason": "invalid_leverage_bracket"}
    if initial_margin > margin:
        return {"allowed": False, "reason": "insufficient_available_margin", "initial_margin": _decimal_text(initial_margin)}
    return {"allowed": True, "reason": "allowed", "notional": _decimal_text(notional),
            "initial_margin": _decimal_text(initial_margin), "bracket": bracket}


def plan_startup_admission(
    *, metadata: dict[str, dict[str, object]], requested: tuple[str, ...] | list[str],
    desired_quantities: dict[str, object], prices: dict[str, object],
    account: dict[str, object], risk: dict[str, object],
    per_symbol: dict[str, dict[str, object]] | None = None,
    leverage_brackets: object | None = None,
    max_active_symbols: int = 25,
) -> dict[str, object]:
    """Plan a receipt-only startup universe; no symbol may quote before this passes.

    Quantities are rounded down to venue LOT_SIZE steps.  A symbol which cannot
    satisfy its own metadata or the remaining portfolio budget is rejected while
    other valid symbols remain active.  Invalid global configuration is fatal.
    """
    symbols = tuple(requested)
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("requested symbols are invalid")
    if not isinstance(max_active_symbols, int) or max_active_symbols <= 0:
        raise ValueError("risk configuration is invalid")
    if not isinstance(metadata, dict) or any(s not in metadata for s in symbols):
        raise ValueError("metadata is incomplete")
    if set(desired_quantities) != set(symbols) or set(prices) != set(symbols):
        raise ValueError("quantity and price maps must cover requested symbols")
    if not isinstance(account, dict) or not isinstance(risk, dict):
        raise ValueError("risk configuration is invalid")
    try:
        margin_value = account["available_margin"] if "available_margin" in account else parse_account_available_margin(account)
        available_margin = Decimal(str(margin_value))
        budgets = {name: Decimal(str(risk[name])) for name in ("gross_budget", "net_budget", "pending_budget", "volatility_budget")}
        concentration = Decimal(str(risk["concentration_limit"]))
        liquidity_fraction = Decimal(str(risk["liquidity_fraction"]))
    except (KeyError, InvalidOperation, ValueError) as error:
        raise ValueError("risk configuration is invalid") from error
    if any(not v.is_finite() or v <= 0 for v in (available_margin, *budgets.values())) or not 0 < concentration <= 1 or not 0 < liquidity_fraction <= 1:
        raise ValueError("risk configuration is invalid")
    per_symbol = per_symbol or {}
    parsed_brackets = parse_leverage_brackets(leverage_brackets) if leverage_brackets is not None else {}
    accepted: list[dict[str, object]] = []
    quantities: dict[str, str] = {}
    rejected: dict[str, str] = {}

    def risk_rows() -> list[dict[str, object]]:
        return accepted

    for symbol in symbols:
        if len(accepted) >= max_active_symbols:
            rejected[symbol] = "active_symbol_budget_exceeded"
            continue
        try:
            row = metadata[symbol]
            if "filters" in row:
                filters = row.get("filters")
                if not isinstance(filters, list) or not any(isinstance(item, dict) and item.get("filterType") in {"NOTIONAL", "MIN_NOTIONAL"} for item in filters):
                    raise ValueError("metadata_min_notional_missing")
                row = _instrument_metadata(row)  # accept raw exchangeInfo rows
            tick = Decimal(str(row["tick_size"])); step = Decimal(str(row["step_size"]))
            min_qty = Decimal(str(row["min_quantity"])); min_notional = Decimal(str(row["min_notional"]))
            max_notional = Decimal(str(row["max_notional"]))
            price = Decimal(str(prices[symbol])); desired = Decimal(str(desired_quantities[symbol]))
            if any(not v.is_finite() or v <= 0 for v in (tick, step, min_qty, min_notional, max_notional, price, desired)):
                raise ValueError("invalid_metadata_or_quantity")
            if not _aligned(price, tick):
                raise ValueError("price_not_aligned")
            quantity = _floor_step(desired, step)
            if quantity < min_qty:
                raise ValueError("quantity_below_min_qty")
            if quantity * price < min_notional:
                raise ValueError("quantity_below_min_notional")
            if quantity * price > max_notional:
                quantity = _floor_step(max_notional / price, step)
            if quantity < min_qty or quantity * price < min_notional:
                raise ValueError("quantity_above_max_notional")
            if parsed_brackets:
                order_check = admit_order(row if "filters" in row else metadata[symbol], parsed_brackets.get(symbol, []), price=price, quantity=quantity, available_margin=available_margin)
                if not order_check["allowed"]:
                    raise ValueError(str(order_check["reason"]))
            extra = per_symbol.get(symbol, {})
            bracket_rate = (Decimal(str(next((b["initial_margin_rate"] for b in parsed_brackets.get(symbol, [])
                                               if Decimal(str(b["notional_floor"])) <= quantity * price <= Decimal(str(b["max_notional"]))), "1")))
                            if parsed_brackets else Decimal("1"))
            base = {"symbol": symbol, "position": float(extra.get("position", 0)), "pending_buy": float(extra.get("pending_buy", 0)), "pending_sell": float(extra.get("pending_sell", 0)), "candidate": float(quantity), "is_buy": extra.get("is_buy", True), "mark": float(price), "liquidity": float(extra.get("liquidity_notional", float(max_notional))), "volatility": float(extra.get("volatility", 0)), "margin_rate": float(extra.get("margin_rate", bracket_rate)), "correlation_weight": float(extra.get("correlation_weight", 0))}
            candidate = quantity
            # Reduce to the largest step which fits all portfolio budgets.
            def fits(q: Decimal) -> bool:
                trial = dict(base); trial["candidate"] = float(q)
                try:
                    result = PortfolioRiskController(float(budgets["gross_budget"]), float(budgets["net_budget"]), float(budgets["pending_budget"]), float(budgets["volatility_budget"]), float(concentration), float(liquidity_fraction), float(available_margin)).evaluate(risk_rows() + [trial])
                except (ValueError, OverflowError):
                    return False
                return result["decision"] == "allowed" and q * price <= max_notional
            if not fits(candidate):
                lo = Decimal(0); hi = candidate
                for _ in range(64):
                    mid = _floor_step((lo + hi) / 2, step)
                    if mid > lo and fits(mid): lo = mid
                    else: hi = mid
                candidate = lo
            if candidate < min_qty or candidate * price < min_notional:
                raise ValueError("risk_budget_exceeded")
            base["candidate"] = float(candidate)
            accepted.append(base)
            quantities[symbol] = format(candidate, "f")
        except (KeyError, InvalidOperation, ValueError, TypeError) as error:
            rejected[symbol] = str(error) if str(error) else "invalid_metadata_or_quantity"
    active_symbols = tuple(quantities)
    if accepted:
        final_risk = PortfolioRiskController(
            float(budgets["gross_budget"]), float(budgets["net_budget"]),
            float(budgets["pending_budget"]), float(budgets["volatility_budget"]),
            float(concentration), float(liquidity_fraction), float(available_margin),
        ).evaluate(accepted)
        utilization = final_risk["utilization"]
    else:
        utilization = {"gross": 0.0, "net": 0.0, "pending": 0.0, "correlation": 0.0, "concentration": 0.0, "volatility": 0.0}
    risk_budget = {
        "gross_budget": format(budgets["gross_budget"], "f"),
        "net_budget": format(budgets["net_budget"], "f"),
        "pending_budget": format(budgets["pending_budget"], "f"),
        "volatility_budget": format(budgets["volatility_budget"], "f"),
        "available_margin": format(available_margin, "f"),
        "concentration_limit": format(concentration, "f"),
        "liquidity_fraction": format(liquidity_fraction, "f"),
        "utilization": utilization,
    }
    receipt = {
        "version": 1,
        "requested": list(symbols),
        "active_symbols": list(active_symbols),
        "quantities": quantities,
        "rejected": rejected,
        "risk_budget": risk_budget,
        "orders_submitted": 0,
        "venue_connected": False,
    }
    receipt_hash = hashlib.sha256(json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        **receipt,
        "active_symbols": active_symbols,
        "status": "PASS" if active_symbols else "BLOCKED",
        "requested_count": len(symbols),
        "admitted_count": len(active_symbols),
        "max_active_symbols": max_active_symbols,
        "risk_inputs": tuple(accepted),
        "receipt_hash": receipt_hash,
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
