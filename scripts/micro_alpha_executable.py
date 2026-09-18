from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from math import isfinite


def _tick(value: float, tick_size: float) -> float:
    quantum = Decimal(str(tick_size))
    return float((Decimal(str(value)) / quantum).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * quantum)


def compare_executable_shadow_quotes(
    *,
    bid: float,
    ask: float,
    tick_size: float,
    baseline_reservation: float,
    candidate_reservation: float,
    half_spread: float,
) -> dict[str, object]:
    """Produce baseline/candidate executable quote shadows without submitting."""
    values = (bid, ask, tick_size, baseline_reservation, candidate_reservation, half_spread)
    if any(isinstance(value, bool) or not isfinite(value) for value in values):
        raise ValueError("inputs must be finite")
    if bid <= 0.0 or ask <= bid or tick_size <= 0.0 or half_spread <= 0.0:
        raise ValueError("prices, tick size, and spread must be positive")

    def variant(reservation: float) -> dict[str, float]:
        candidate_bid = _tick(reservation - half_spread, tick_size)
        candidate_ask = _tick(reservation + half_spread, tick_size)
        if candidate_bid >= candidate_ask or candidate_bid >= ask or candidate_ask <= bid:
            raise ValueError("shadow quote is not passive")
        return {
            "reservation_price": reservation,
            "bid_price": candidate_bid,
            "ask_price": candidate_ask,
            "bid_post_only": 1.0,
            "ask_post_only": 1.0,
            "reduce_only": 0.0,
        }

    baseline = variant(baseline_reservation)
    candidate = variant(candidate_reservation)
    return {
        "status": "RESEARCH_ONLY",
        "default_quote_impact": False,
        "baseline": baseline,
        "candidate": candidate,
        "candidate_reservation_delta": candidate_reservation - baseline_reservation,
        "candidate_bid_delta": candidate["bid_price"] - baseline["bid_price"],
        "candidate_ask_delta": candidate["ask_price"] - baseline["ask_price"],
    }
