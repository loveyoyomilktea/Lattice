from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any


@dataclass
class RuntimeQuoteState:
    """Owned runtime state for exactly one instrument.

    This is an observation/state boundary only: it does not submit orders or
    change quote parameters. Signal and quote sequences are monotonic and an
    order can only be owned by the instrument which adopted it.
    """

    instrument: str
    last_signal_sequence: int | None = None
    last_quote_sequence: int | None = None
    signal: dict[str, float] | None = None
    queue_context: dict[str, Any] | None = None
    bid_price: float | None = None
    ask_price: float | None = None
    active_order_id: str | None = None
    pending_order_id: str | None = None

    def record_signal(self, sequence: int, *, ofi: float, queue_pressure: float, realized_volatility: float) -> None:
        values = (ofi, queue_pressure, realized_volatility)
        if sequence < 1 or any(not isfinite(value) for value in values):
            raise ValueError("invalid signal state")
        if self.last_signal_sequence is not None and sequence <= self.last_signal_sequence:
            raise ValueError("non-monotonic signal sequence")
        self.last_signal_sequence = sequence
        self.signal = {
            "ofi": ofi,
            "queue_pressure": queue_pressure,
            "realized_volatility": realized_volatility,
        }

    def record_queue_context(self, context: dict[str, Any]) -> None:
        if not isinstance(context, dict):
            raise ValueError("queue context must be a mapping")
        for key in ("own_ahead", "same_side_depth", "opposite_depth"):
            value = context.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0.0:
                raise ValueError("invalid queue context")
        if context["same_side_depth"] <= 0.0 or context["opposite_depth"] <= 0.0:
            raise ValueError("invalid queue context")
        self.queue_context = dict(context)

    def record_quote(self, source_sequence: int, *, bid_price: float, ask_price: float) -> None:
        if self.last_signal_sequence != source_sequence:
            raise ValueError("quote signal sequence is stale or missing")
        if any(not isfinite(value) for value in (bid_price, ask_price)) or bid_price <= 0.0 or bid_price >= ask_price:
            raise ValueError("quote prices must be finite, positive, and non-crossing")
        if self.last_quote_sequence is not None and source_sequence <= self.last_quote_sequence:
            raise ValueError("non-monotonic quote sequence")
        self.last_quote_sequence = source_sequence
        self.bid_price = bid_price
        self.ask_price = ask_price

    def adopt_order(self, order_id: str) -> None:
        if not order_id or self.active_order_id is not None:
            raise ValueError("instrument already owns an active order")
        self.active_order_id = order_id

    def mark_order_pending(self, order_id: str) -> None:
        if self.active_order_id != order_id:
            raise ValueError("order is not owned by instrument")
        self.pending_order_id = order_id

    def mark_order_terminal(self, order_id: str) -> None:
        if self.active_order_id != order_id:
            raise ValueError("order is not owned by instrument")
        self.active_order_id = None
        self.pending_order_id = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "instrument": self.instrument,
            "last_signal_sequence": self.last_signal_sequence,
            "last_quote_sequence": self.last_quote_sequence,
            "signal": None if self.signal is None else dict(self.signal),
            "queue_context": None if self.queue_context is None else dict(self.queue_context),
            "bid_price": self.bid_price,
            "ask_price": self.ask_price,
            "active_order_id": self.active_order_id,
            "pending_order_id": self.pending_order_id,
        }


class RuntimeQuoteStateStore:
    """Explicit per-instrument ownership map; no cross-symbol fallback."""

    def __init__(self, instruments: tuple[str, ...] | list[str]) -> None:
        if not instruments or len(set(instruments)) != len(instruments):
            raise ValueError("instruments must be non-empty and unique")
        self._states = {instrument: RuntimeQuoteState(instrument) for instrument in instruments}

    def for_instrument(self, instrument: str) -> RuntimeQuoteState:
        try:
            return self._states[instrument]
        except KeyError as error:
            raise ValueError("unknown instrument") from error

    def snapshots(self) -> dict[str, dict[str, Any]]:
        return {instrument: state.snapshot() for instrument, state in self._states.items()}
