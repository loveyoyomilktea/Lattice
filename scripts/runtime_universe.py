from __future__ import annotations

from decimal import Decimal, InvalidOperation
from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass
class RuntimeInstrumentState:
    lifecycle: str = "active"
    signal_sequence: int = 0
    quote_sequence: int = 0
    owned_open_orders: int = 0
    nonzero_positions: int = 0
    reconciled: bool = False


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
