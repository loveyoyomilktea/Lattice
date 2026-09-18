from __future__ import annotations

from math import isfinite


def summarize_queue_proxy(values: list[float] | tuple[float, ...]) -> dict[str, float | int]:
    if not values:
        raise ValueError("queue proxy sample must not be empty")
    if any(isinstance(value, bool) or not isfinite(value) or value < -1.0 or value > 1.0 for value in values):
        raise ValueError("queue proxy must be finite and bounded")
    return {
        "count": len(values),
        "positive": sum(value > 0.0 for value in values),
        "negative": sum(value < 0.0 for value in values),
        "zero": sum(value == 0.0 for value in values),
        "min": min(values),
        "max": max(values),
    }
