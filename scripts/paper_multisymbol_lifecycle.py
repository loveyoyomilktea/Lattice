from __future__ import annotations

from math import isfinite

MAKER_FEE_RATE = 0.0002
FLATTEN_FEE_RATE = 0.0004


def _positive(value: float, label: str) -> None:
    if not isfinite(value) or value <= 0.0:
        raise ValueError(f"{label} must be positive and finite")


def run_multisymbol_paper_lifecycle(cases: list[dict[str, object]]) -> dict[str, object]:
    if not cases:
        raise ValueError("paper lifecycle cases must not be empty")
    instruments = [str(case.get("instrument", "")) for case in cases]
    if any(not instrument for instrument in instruments) or len(set(instruments)) != len(instruments):
        raise ValueError("instruments must be non-empty and unique")
    baseline = {
        "cases": len(cases), "fills": 0, "partial_fills": 0,
        "flattened_quantity": 0.0, "open_quantity": 0.0,
        "maker_fee": 0.0, "flatten_fee": 0.0, "realized_net": 0.0,
        "position_isolated": True,
    }
    candidate = dict(baseline)
    per_instrument: dict[str, dict[str, object]] = {}
    for case in cases:
        try:
            instrument = str(case["instrument"])
            baseline_bid = float(case["baseline_bid"])
            candidate_bid = float(case["candidate_bid"])
            trade_price = float(case["trade_price"])
            entry_quantity = float(case["entry_quantity"])
            partial_fill_quantity = float(case["partial_fill_quantity"])
            horizon_mid = float(case["horizon_mid"])
            tick_size = float(case["tick_size"])
            aggressor_side = str(case["aggressor_side"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError("paper lifecycle case fields are invalid") from error
        for value, label in ((baseline_bid, "baseline bid"), (candidate_bid, "candidate bid"), (trade_price, "trade price"), (entry_quantity, "entry quantity"), (partial_fill_quantity, "partial fill quantity"), (horizon_mid, "horizon mid"), (tick_size, "tick size")):
            _positive(value, label)
        if aggressor_side not in {"BUY", "SELL"}:
            raise ValueError("aggressor side is invalid")
        if partial_fill_quantity > entry_quantity:
            raise ValueError("partial fill quantity exceeds entry quantity")
        if aggressor_side != "SELL":
            candidate_fill = 0.0
        else:
            candidate_fill = partial_fill_quantity if trade_price <= candidate_bid + tick_size / 2.0 else 0.0
        item = {
            "entry_fills": 1 if candidate_fill else 0,
            "partial_fills": 1 if candidate_fill else 0,
            "entry_quantity": candidate_fill,
            "flattened_quantity": candidate_fill,
            "open_quantity": 0.0,
            "maker_fee": candidate_fill * trade_price * MAKER_FEE_RATE,
            "flatten_fee": candidate_fill * horizon_mid * FLATTEN_FEE_RATE,
            "realized_net": candidate_fill * (horizon_mid - trade_price) - candidate_fill * trade_price * MAKER_FEE_RATE - candidate_fill * horizon_mid * FLATTEN_FEE_RATE,
            "position_isolated": True,
        }
        per_instrument[instrument] = item
        if candidate_fill:
            candidate["fills"] += 1
            candidate["partial_fills"] += 1
            candidate["flattened_quantity"] += candidate_fill
            candidate["maker_fee"] += item["maker_fee"]
            candidate["flatten_fee"] += item["flatten_fee"]
            candidate["realized_net"] += item["realized_net"]
    return {
        "status": "PAPER_LIFECYCLE_RESEARCH_ONLY",
        "default_quote_impact": False,
        "baseline": baseline,
        "candidate": candidate,
        "per_instrument": per_instrument,
        "lifecycle": "candidate partial entry -> flatten actual filled quantity; no overflattening",
        "fee_model": {"maker_fee_rate": MAKER_FEE_RATE, "flatten_fee_rate": FLATTEN_FEE_RATE},
    }
