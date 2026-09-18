from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReconnectPlan:
    thresholds: tuple[int, ...]
    complete_by_quotes: int
    available_quotes: int | None
    status: str


def plan_reconnect_triggers(*, count: int, first_threshold: int, repeat_step: int, available_quotes: int | None = None) -> ReconnectPlan:
    if count < 1 or first_threshold < 1 or repeat_step < 1:
        raise ValueError("reconnect plan inputs must be positive")
    if available_quotes is not None and available_quotes < 0:
        raise ValueError("available quote budget must be non-negative")
    thresholds = (first_threshold,) + tuple(repeat_step * (index + 1) for index in range(1, count))
    complete_by = thresholds[-1]
    status = "PLANNED" if available_quotes is None or available_quotes >= complete_by else "INCOMPLETE_BUDGET"
    return ReconnectPlan(thresholds, complete_by, available_quotes, status)


def next_reconnect_threshold(requests_completed: int, first: int, repeat_step: int) -> int:
    if requests_completed < 0 or first < 1 or repeat_step < 1:
        raise ValueError("reconnect threshold inputs invalid")
    return first if requests_completed == 0 else repeat_step * (requests_completed + 1)
