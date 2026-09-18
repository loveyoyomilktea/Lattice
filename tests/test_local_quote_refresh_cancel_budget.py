import pytest

from scripts.local_quote_refresh_cancel_budget import run_stress


def test_quote_refresh_cancel_receipt_counts_events_and_rates():
    result = run_stress(
        [
            {"action": "refresh"},
            {"action": "cancel"},
            {"action": "refresh"},
            {"action": "fill"},
        ],
        ["signed:GET:/fapi/v1/openOrders", "signed:DELETE:/fapi/v1/order"],
        max_weight=10,
    )

    assert result["status"] == "PASS_LOCAL_QUOTE_REFRESH_CANCEL_BUDGET"
    assert result["order_events"] == 4
    assert result["refresh_count"] == 2
    assert result["cancel_count"] == 1
    assert result["refresh_rate"] == pytest.approx(0.5)
    assert result["cancel_rate"] == pytest.approx(0.25)
    assert result["weight_usage"] == 2
    assert result["budget_violations"] == 0
    assert result["network_calls"] == 0


def test_budget_violation_is_recorded_without_network_access():
    result = run_stress(
        [{"action": "refresh"}],
        ["public:GET:/fapi/v1/depth", "signed:GET:/fapi/v2/positionRisk"],
        max_weight=5,
    )

    assert result["status"] == "PASS_LOCAL_QUOTE_REFRESH_CANCEL_BUDGET"
    assert result["weight_usage"] == 5
    assert result["budget_violations"] == 1
    assert result["blocked_categories"] == ["signed:GET:/fapi/v2/positionRisk"]
    assert result["network_calls"] == 0


def test_418_quarantine_fails_closed_for_followup_category():
    result = run_stress(
        [{"action": "refresh"}],
        ["signed:GET:/fapi/v1/openOrders", "signed:GET:/fapi/v1/openOrders"],
        max_weight=10,
        trigger_418_at=1,
    )

    assert result["status"] == "PASS_LOCAL_QUOTE_REFRESH_CANCEL_BUDGET"
    assert result["http_418_fail_closed"] is True
    assert result["budget_violations"] == 1
    assert result["blocked_categories"] == ["signed:GET:/fapi/v1/openOrders"]
    assert result["transport_calls"] == 0


def test_invalid_order_event_and_category_fail_closed():
    with pytest.raises(ValueError, match="order event"):
        run_stress([{"kind": "refresh"}], [])
    with pytest.raises(ValueError, match="endpoint category"):
        run_stress([], ["unknown:endpoint"])
