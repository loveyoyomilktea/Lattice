from __future__ import annotations

from math import isfinite


def _finite(values: tuple[float, ...]) -> None:
    if any(isinstance(value, bool) or not isfinite(value) for value in values):
        raise ValueError("inputs must be finite")


def compare_shadow_quote_variants(
    *,
    mid: float,
    bid: float,
    ask: float,
    obi: float,
    ofi: float,
    candidate_weight: float,
    tick_size: float,
) -> dict[str, object]:
    """Compare a current-state reservation overlay without changing orders.

    The baseline and candidate deliberately share the same executable quote
    prices in this first identifiable contract. The candidate changes only the
    virtual reservation contribution, allowing attribution of the center
    component without introducing a new execution model or default behavior.
    """
    _finite((mid, bid, ask, obi, ofi, candidate_weight, tick_size))
    if mid <= 0.0 or bid <= 0.0 or ask <= bid or tick_size <= 0.0:
        raise ValueError("prices and tick size must be positive; ask above bid")
    if abs(obi) > 1.0 or abs(ofi) > 1.0:
        raise ValueError("signal values must be bounded")
    if candidate_weight < 0.0:
        raise ValueError("candidate weight must be non-negative")
    baseline_reservation = mid + 0.1 * obi
    candidate_reservation = baseline_reservation + candidate_weight * 0.1 * ofi
    for value in (baseline_reservation, candidate_reservation):
        if not isfinite(value):
            raise ValueError("reservation must be finite")
    common = {
        "bid_price": bid,
        "ask_price": ask,
        "bid_post_only": 1.0,
        "ask_post_only": 1.0,
        "reduce_only": 0.0,
    }
    return {
        "status": "RESEARCH_ONLY",
        "default_quote_impact": False,
        "candidate_definition": "baseline_reservation + candidate_weight * 0.1 * OFI",
        "baseline": {**common, "reservation_price": baseline_reservation, "obi": obi, "ofi": ofi},
        "candidate": {**common, "reservation_price": candidate_reservation, "obi": obi, "ofi": ofi},
    }
