from __future__ import annotations


def reconnect_trigger(current_events: int, threshold: int, already_requested: bool) -> bool:
    if current_events < 0 or threshold < 1:
        raise ValueError("reconnect trigger inputs invalid")
    return not already_requested and current_events >= threshold


def mark_reconnect_requested(requested: int, limit: int) -> int:
    if requested < 0 or limit < 1 or requested >= limit:
        raise ValueError("reconnect request budget exhausted")
    return requested + 1
