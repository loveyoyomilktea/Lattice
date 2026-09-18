from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

MAKER_FEE_RATE = 0.0002
FLATTEN_FEE_RATE = 0.0004



STRATIFICATION_FIELDS = (
    "instrument",
    "horizon_ms",
    "volatility_regime",
    "inventory_regime",
    "direction",
    "reconnect_mode",
)


def run_stratified_paper_cohort(cases: list[dict[str, object]]) -> dict[str, object]:
    """Aggregate frozen fee-aware observations without enabling candidate quotes."""
    if not cases:
        raise ValueError("stratified paper cohort must not be empty")
    groups: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for case in cases:
        try:
            key = tuple(case[field] for field in STRATIFICATION_FIELDS)
        except KeyError as error:
            raise ValueError("stratification fields are incomplete") from error
        if any(value is None or value == "" for value in key):
            raise ValueError("stratification fields are invalid")
        groups.setdefault(key, []).append(case)
    results = []
    for key in sorted(groups, key=lambda values: tuple(str(value) for value in values)):
        summary = run_paper_cohort(groups[key])
        results.append({
            "strata": dict(zip(STRATIFICATION_FIELDS, key)),
            "cases": len(groups[key]),
            "baseline": summary["baseline"],
            "candidate": summary["candidate"],
        })
    return {
        "status": "PAPER_STRATIFIED_RESEARCH_ONLY",
        "stratification_fields": list(STRATIFICATION_FIELDS),
        "groups": results,
        "promotion_status": "RESEARCH_ONLY",
        "default_quote_impact": False,
        "evidence_boundary": "local deterministic Paper fee-aware attribution only; no venue or production evidence",
    }


def _quantize(value: float, tick_size: float) -> float:
    return float((Decimal(str(value)) / Decimal(str(tick_size))).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * Decimal(str(tick_size)))


def _finite_positive(value: float, label: str) -> None:
    if not isfinite(value) or value <= 0.0:
        raise ValueError(f"{label} must be positive and finite")


def run_paper_cohort(cases: list[dict[str, object]]) -> dict[str, object]:
    if not cases:
        raise ValueError("paper cohort must not be empty")
    totals = {
        "cases": 0, "fills": 0, "maker_fee": 0.0,
        "flatten_fee": 0.0, "adverse_selection_bps_sum": 0.0,
        "realized_net": 0.0,
    }
    by_variant = {"baseline": dict(totals), "candidate": dict(totals)}
    for case in cases:
        try:
            bid = float(case["bid"]); ask = float(case["ask"])
            entry_mid = float(case["entry_mid"]); horizon_mid = float(case["horizon_mid"])
            baseline_reservation = float(case["baseline_reservation"])
            candidate_reservation = float(case["candidate_reservation"])
            half_spread = float(case["half_spread"]); tick_size = float(case["tick_size"])
            trade_price = float(case["trade_price"]); quantity = float(case["quantity"])
            aggressor_side = str(case["aggressor_side"])
            instrument = str(case["instrument"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("paper case fields are invalid") from error
        for value, label in ((bid, "bid"), (ask, "ask"), (entry_mid, "entry mid"), (horizon_mid, "horizon mid"), (half_spread, "half spread"), (tick_size, "tick size"), (trade_price, "trade price"), (quantity, "quantity")):
            _finite_positive(value, label)
        if ask <= bid or aggressor_side not in {"BUY", "SELL"} or not instrument:
            raise ValueError("paper case has invalid book or aggressor")
        if not all(isfinite(value) for value in (baseline_reservation, candidate_reservation)):
            raise ValueError("reservation must be finite")
        for variant_name, reservation in (("baseline", baseline_reservation), ("candidate", candidate_reservation)):
            quote_bid = _quantize(reservation - half_spread, tick_size)
            quote_ask = _quantize(reservation + half_spread, tick_size)
            if quote_bid >= quote_ask or quote_bid >= ask or quote_ask <= bid:
                raise ValueError("paper quote is not passive")
            stats = by_variant[variant_name]
            stats["cases"] += 1
            # Strict passive fill: sell aggressor consumes our bid at/above it.
            filled = aggressor_side == "SELL" and trade_price <= quote_bid
            if not filled:
                continue
            stats["fills"] += 1
            entry_fee = trade_price * quantity * MAKER_FEE_RATE
            flatten_fee = horizon_mid * quantity * FLATTEN_FEE_RATE
            markout_move = horizon_mid - trade_price
            adverse_bps = max(0.0, -markout_move / trade_price * 10_000.0)
            realized = (horizon_mid - trade_price) * quantity - entry_fee - flatten_fee
            stats["maker_fee"] += entry_fee
            stats["flatten_fee"] += flatten_fee
            stats["adverse_selection_bps_sum"] += adverse_bps
            stats["realized_net"] += realized
    for stats in by_variant.values():
        fills = int(stats["fills"])
        stats["mean_adverse_selection_bps"] = stats["adverse_selection_bps_sum"] / fills if fills else None
        del stats["adverse_selection_bps_sum"]
    return {
        "status": "PAPER_RESEARCH_ONLY",
        "default_quote_impact": False,
        "fill_model": "passive BUY fills only when aggressor_side=SELL and trade_price <= quantized quote bid; flatten marked at horizon_mid",
        "fee_model": {"maker_fee_rate": MAKER_FEE_RATE, "flatten_fee_rate": FLATTEN_FEE_RATE},
        "baseline": by_variant["baseline"],
        "candidate": by_variant["candidate"],
    }
