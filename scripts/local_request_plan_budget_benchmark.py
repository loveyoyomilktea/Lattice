"""Local request-plan/budget receipt; plans requests without network access."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.binance_rest_safety import BinanceRateLimitBlocked, RequestBudget
RECEIPT_VERSION = 1
REQUEST_PLAN = (
    "public:GET:/fapi/v1/exchangeInfo",
    "public:GET:/fapi/v1/depth",
    "signed:GET:/fapi/v2/account",
    "signed:GET:/fapi/v2/positionRisk",
    "signed:GET:/fapi/v1/openOrders",
)


def run_benchmark(maximum: int = len(REQUEST_PLAN)) -> dict[str, object]:
    if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 1:
        raise ValueError("maximum must be a positive integer")
    budget = RequestBudget(maximum)
    planned = len(REQUEST_PLAN)
    consumed = 0
    blocked = False
    for category in REQUEST_PLAN:
        try:
            budget.consume(category)
            consumed += 1
        except BinanceRateLimitBlocked:
            blocked = True
            break
    snapshot = budget.snapshot()
    passed = consumed == min(maximum, planned) and snapshot["used"] == consumed
    if maximum >= planned:
        passed = passed and not blocked and snapshot["remaining"] == maximum - planned
    else:
        passed = passed and blocked and snapshot["remaining"] == 0
    return {
        "receipt_version": RECEIPT_VERSION,
        "receipt_type": "local_request_plan_budget",
        "status": "PASS_LOCAL_REQUEST_PLAN_BUDGET" if passed else "BLOCKED",
        "request_plan": list(REQUEST_PLAN),
        "planned_requests": planned,
        "consumed_requests": consumed,
        "budget": snapshot,
        "budget_exhaustion_observed": blocked,
        "network_calls": 0,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "Local request-plan accounting and finite in-process budget only; no network, venue latency, or production capacity evidence.",
    }


if __name__ == "__main__":
    output = run_benchmark()
    path = ROOT / "evidence" / "LOCAL-REQUEST-PLAN-BUDGET-BENCHMARK-latest.json"
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
