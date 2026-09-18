import pytest

from scripts.reconnect_control import mark_reconnect_requested, reconnect_trigger


def test_reconnect_trigger_is_bounded_and_one_shot():
    assert not reconnect_trigger(19, 20, False)
    assert reconnect_trigger(20, 20, False)
    assert not reconnect_trigger(20, 20, True)


def test_reconnect_budget_rejects_invalid_or_exhausted_requests():
    assert mark_reconnect_requested(0, 1) == 1
    with pytest.raises(ValueError):
        mark_reconnect_requested(1, 1)
    with pytest.raises(ValueError):
        reconnect_trigger(-1, 20, False)