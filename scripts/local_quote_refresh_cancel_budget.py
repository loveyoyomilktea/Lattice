"""Network-free quote refresh/cancel and request-budget stress receipt.

This harness only accounts for supplied order events and endpoint categories. It
never opens a socket; HTTP 418 is represented by quarantining the local shared
ledger and proving that the next request is rejected before transport.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.binance_rest_safety import (
    BinanceRateLimitBlocked,
    SharedRequestGovernor,
    endpoint_weight,
)

RECEIPT_VERSION = 1


def run_stress(
    order_events: list[dict[str, object]],
    endpoint_categories: list[str],
    *,
    max_weight: int = 1200,
    trigger_418_at: int | None = None,
) -> dict[str, object]:
    """Return a bounded local receipt for quote lifecycle and request pressure.

    ``trigger_418_at`` is one-based and injects a local 418 quarantine after
    that many successful category acquisitions. No network transport is used.
    Refresh/cancel rates use all supplied order events as their denominator.
    """
    if isinstance(max_weight, bool) or not isinstance(max_weight, int) or max_weight < 1:
        raise ValueError("max_weight must be a positive integer")
    if trigger_418_at is not None and (
        isinstance(trigger_418_at, bool) or not isinstance(trigger_418_at, int) or trigger_418_at < 1
    ):
        raise ValueError("trigger_418_at must be a positive integer or None")

    refresh_count = 0
    cancel_count = 0
    for event in order_events:
        if not isinstance(event, dict) or not isinstance(event.get("action"), str):
            raise ValueError("order event must contain an action")
        refresh_count += event["action"] == "refresh"
        cancel_count += event["action"] == "cancel"
    for category in endpoint_categories:
        try:
            endpoint_weight(category)  # validate all inputs before accounting starts
        except BinanceRateLimitBlocked as error:
            raise ValueError(f"endpoint category is invalid: {category}") from error

    with TemporaryDirectory(prefix="lattice-quote-budget-") as temporary:
        ledger = Path(temporary) / "governor.json"
        governor = SharedRequestGovernor(
            ledger, max_weight=max_weight, window_seconds=60, minimum_interval=0
        )
        blocked_categories: list[str] = []
        successful_requests = 0
        transport_calls = 0
        http_418_fail_closed = False
        for category in endpoint_categories:
            try:
                governor.acquire(category, weight=endpoint_weight(category), now=1_000)
                successful_requests += 1
                if trigger_418_at == successful_requests:
                    governor.quarantine(status=418, cooldown_until=10_000, now=1_000)
                    http_418_fail_closed = True
            except BinanceRateLimitBlocked:
                blocked_categories.append(category)

        snapshot = governor._read()
        weight_usage = int(snapshot.get("used_weight", 0) or 0)
        category_usage = snapshot.get("categories", {})
        if not isinstance(category_usage, dict):
            category_usage = {}
        weight_remaining = max_weight - weight_usage
        budget_violations = len(blocked_categories)

    event_count = len(order_events)
    denominator = event_count or 1
    passed = transport_calls == 0
    # A receipt is valid when every supplied category either acquired or was
    # explicitly accounted as a local budget/quarantine violation.
    passed = passed and successful_requests + budget_violations == len(endpoint_categories)
    if trigger_418_at is not None:
        passed = passed and http_418_fail_closed and budget_violations >= 1

    return {
        "receipt_version": RECEIPT_VERSION,
        "receipt_type": "local_quote_refresh_cancel_request_budget",
        "status": "PASS_LOCAL_QUOTE_REFRESH_CANCEL_BUDGET" if passed else "BLOCKED",
        "order_events": event_count,
        "refresh_count": refresh_count,
        "cancel_count": cancel_count,
        "refresh_rate": refresh_count / denominator,
        "cancel_rate": cancel_count / denominator,
        "endpoint_categories": list(endpoint_categories),
        "successful_requests": successful_requests,
        "weight_usage": weight_usage,
        "weight_remaining": weight_remaining,
        "category_usage": category_usage,
        "weight_budget": max_weight,
        "budget_violations": budget_violations,
        "blocked_categories": blocked_categories,
        "http_418_fail_closed": http_418_fail_closed,
        "transport_calls": transport_calls,
        "network_calls": 0,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "Local order-event accounting and weighted request governor only; no network, venue, or production evidence.",
    }


def main() -> None:
    events = [{"action": "refresh"}, {"action": "cancel"}, {"action": "refresh"}]
    categories = [
        "signed:GET:/fapi/v1/openOrders",
        "signed:DELETE:/fapi/v1/order",
    ]
    output = run_stress(events, categories, trigger_418_at=1)
    root = Path(__file__).resolve().parents[1]
    path = root / "evidence" / "LOCAL-QUOTE-REFRESH-CANCEL-REQUEST-BUDGET-latest.json"
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()
