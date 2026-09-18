from scripts.local_request_plan_budget_benchmark import run_benchmark


def test_request_plan_budget_receipt_is_bounded_and_network_free():
    result = run_benchmark()
    assert result["status"] == "PASS_LOCAL_REQUEST_PLAN_BUDGET"
    assert result["planned_requests"] == 5
    assert result["consumed_requests"] == 5
    assert result["budget"]["remaining"] == 0
    assert result["network_calls"] == 0
    assert result["venue_connected"] is False


def test_request_plan_budget_fails_closed_when_plan_exceeds_budget():
    result = run_benchmark(maximum=2)
    assert result["status"] == "PASS_LOCAL_REQUEST_PLAN_BUDGET"
    assert result["consumed_requests"] == 2
    assert result["budget_exhaustion_observed"] is True
    assert result["budget"]["remaining"] == 0
