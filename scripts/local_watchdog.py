"""Local-only watchdog contract validation; never connects or submits orders."""
from __future__ import annotations

import math


def validate_watchdog_contract(
    receipt: object,
    *,
    now: float,
    max_age_seconds: float = 30.0,
) -> dict[str, object]:
    """Validate freshness and fail-closed safety fields in a local receipt."""
    if not isinstance(receipt, dict):
        return {"valid": False, "alert": "WATCHDOG_CONTRACT_FAILED", "reason": "receipt is not an object"}
    heartbeat = receipt.get("heartbeat_at")
    if (
        not isinstance(heartbeat, (int, float))
        or isinstance(heartbeat, bool)
        or not math.isfinite(float(heartbeat))
        or isinstance(now, bool)
        or not isinstance(now, (int, float))
        or not math.isfinite(float(now))
        or isinstance(max_age_seconds, bool)
        or not isinstance(max_age_seconds, (int, float))
        or not math.isfinite(float(max_age_seconds))
        or max_age_seconds < 0
    ):
        return {"valid": False, "alert": "WATCHDOG_CONTRACT_FAILED", "reason": "heartbeat timestamp is invalid"}
    age = float(now) - float(heartbeat)
    if age < 0 or age > float(max_age_seconds):
        return {
            "valid": False,
            "alert": "WATCHDOG_CONTRACT_FAILED",
            "reason": "stale heartbeat",
            "age_seconds": age,
        }
    if (
        receipt.get("status") != "PASS_LOCAL_WATCHDOG"
        or receipt.get("venue_connected") is not False
        or type(receipt.get("orders_submitted")) is not int
        or receipt.get("orders_submitted") != 0
        or receipt.get("production_readiness") != "NOT_READY"
    ):
        return {
            "valid": False,
            "alert": "WATCHDOG_CONTRACT_FAILED",
            "reason": "local safety boundary is not fail-closed",
            "age_seconds": age,
        }
    return {"valid": True, "alert": None, "age_seconds": age}
