import pytest

from scripts.reconnect_planner import next_reconnect_threshold, plan_reconnect_triggers


def test_reconnect_planner_emits_first_and_repeat_thresholds():
    plan = plan_reconnect_triggers(count=3, first_threshold=20, repeat_step=100)
    assert plan.thresholds == (20, 200, 300)
    assert plan.complete_by_quotes == 300
    assert plan.status == "PLANNED"


def test_reconnect_planner_rejects_budget_that_cannot_reach_threshold():
    plan = plan_reconnect_triggers(count=2, first_threshold=20, repeat_step=100, available_quotes=100)
    assert plan.status == "INCOMPLETE_BUDGET"
    assert plan.thresholds == (20, 200)


def test_reconnect_planner_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        plan_reconnect_triggers(count=0, first_threshold=20, repeat_step=100)


def test_next_reconnect_threshold_matches_runner_semantics():
    assert tuple(next_reconnect_threshold(i, 20, 100) for i in range(3)) == (20, 200, 300)