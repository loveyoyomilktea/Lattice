import pytest

from scripts.local_watchdog import validate_watchdog_contract


def test_watchdog_contract_accepts_fresh_local_safe_receipt():
    result = validate_watchdog_contract(
        {
            "status": "PASS_LOCAL_WATCHDOG",
            "heartbeat_at": 970.0,
            "venue_connected": False,
            "orders_submitted": 0,
            "production_readiness": "NOT_READY",
        },
        now=1000.0,
        max_age_seconds=30.0,
    )
    assert result == {"valid": True, "alert": None, "age_seconds": 30.0}


def test_watchdog_contract_alerts_on_stale_or_unsafe_receipt():
    result = validate_watchdog_contract(
        {
            "status": "PASS_LOCAL_WATCHDOG",
            "heartbeat_at": 900.0,
            "venue_connected": True,
            "orders_submitted": 1,
            "production_readiness": "READY",
        },
        now=1000.0,
        max_age_seconds=30.0,
    )
    assert result["valid"] is False
    assert result["alert"] == "WATCHDOG_CONTRACT_FAILED"
    assert "stale heartbeat" in result["reason"]
