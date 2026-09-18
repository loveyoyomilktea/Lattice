from __future__ import annotations

from math import isfinite


def build_queue_context(
    quote_side: str,
    *,
    own_ahead: float,
    bid_size: float,
    ask_size: float,
    trade_qty: float,
    aggressor_side: str,
) -> dict[str, float | bool]:
    if quote_side not in ("BUY", "SELL") or aggressor_side not in ("BUY", "SELL"):
        raise ValueError("invalid quote or aggressor side")
    values = (own_ahead, bid_size, ask_size, trade_qty)
    if any(isinstance(value, bool) or not isfinite(value) or value < 0.0 for value in values):
        raise ValueError("queue values must be finite and non-negative")
    same_side_depth = bid_size if quote_side == "BUY" else ask_size
    opposite_depth = ask_size if quote_side == "BUY" else bid_size
    if same_side_depth <= 0.0 or opposite_depth <= 0.0 or own_ahead > same_side_depth:
        raise ValueError("queue depth is invalid")
    return {
        "own_ahead": own_ahead,
        "same_side_depth": same_side_depth,
        "opposite_depth": opposite_depth,
        "recent_trade_qty": trade_qty,
        "same_side_trade": quote_side != aggressor_side,
    }
