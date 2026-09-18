from __future__ import annotations

from math import isfinite


# This catalog describes evidence state; it is deliberately not an order router.
_CATALOG = {
    "microprice": {
        "status": "WIRED",
        "role": "reservation",
        "input": "current top-of-book sizes and prices",
        "predicts_future_direction": False,
    },
    "obi": {
        "status": "WIRED",
        "role": "reservation",
        "input": "current multi-level book imbalance",
        "predicts_future_direction": False,
    },
    "ofi": {
        "status": "WIRED",
        "role": "research_overlay",
        "input": "current monotonic book events",
        "predicts_future_direction": False,
    },
    "signed_trade_flow": {
        "status": "WIRED",
        "role": "research_overlay",
        "input": "current aggressor-relative trade events",
        "predicts_future_direction": False,
    },
    "volatility": {
        "status": "WIRED",
        "role": "spread",
        "input": "current event-window realized volatility",
        "predicts_future_direction": False,
    },
    "inventory": {
        "status": "WIRED",
        "role": "risk",
        "input": "exchange-confirmed current position and pending exposure",
        "predicts_future_direction": False,
    },
    "queue_proxy": {
        "status": "SHADOW_ONLY",
        "role": "research_overlay",
        "input": "bounded queue context proxy with own_ahead=0 in current receipt",
        "predicts_future_direction": False,
    },
}


def signal_catalog() -> dict[str, dict[str, object]]:
    """Return a defensive copy of signal evidence metadata."""
    return {name: dict(metadata) for name, metadata in _CATALOG.items()}


def validate_shadow_observation(
    *,
    signal_name: str,
    signal_value: float,
    event_sequence: int,
    event_ts_ns: int,
    horizon_ms: int,
    entry_mid: float,
    horizon_mid: float,
) -> dict[str, object]:
    if signal_name not in _CATALOG:
        raise ValueError("unknown signal")
    if isinstance(signal_value, bool) or not isfinite(signal_value):
        raise ValueError("signal value must be finite")
    if isinstance(event_sequence, bool) or isinstance(event_ts_ns, bool) or event_sequence < 1 or event_ts_ns < 0:
        raise ValueError("event sequence and timestamp must be valid")
    if isinstance(horizon_ms, bool) or horizon_ms <= 0:
        raise ValueError("horizon must be positive")
    if any(isinstance(value, bool) or not isfinite(value) or value <= 0.0 for value in (entry_mid, horizon_mid)):
        raise ValueError("reference mids must be positive and finite")
    directional_markout_bps = (horizon_mid - entry_mid) / entry_mid * 10_000.0
    if not isfinite(directional_markout_bps):
        raise ValueError("markout must be finite")
    return {
        "signal_name": signal_name,
        "signal_value": signal_value,
        "event_sequence": event_sequence,
        "event_ts_ns": event_ts_ns,
        "horizon_ms": horizon_ms,
        "entry_mid": entry_mid,
        "horizon_mid": horizon_mid,
        "directional_markout_bps": directional_markout_bps,
        "evidence_status": "SHADOW_ONLY",
        "affects_default_quote": False,
    }
