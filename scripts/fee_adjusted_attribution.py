"""Unified fee-adjusted trade attribution for local/research evidence.

This module is deliberately independent of quote generation and GLFT.  It
accepts immutable fill/markout observations and produces auditable, stratified
accounting only.
"""
from __future__ import annotations

from collections import defaultdict
import math
from typing import Any, Iterable

GROUP_BY = ("instrument", "horizon", "volatility", "inventory", "direction", "reconnect")
_NUMERIC = (
    "entry_mid", "horizon_mid", "entry_execution_price", "flatten_execution_price",
    "quantity", "maker_fee", "flatten_fee", "funding",
)


def _number(sample: dict[str, Any], name: str) -> float:
    try:
        value = float(sample[name])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{name} must be numeric") from error
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def _dimension(sample: dict[str, Any], name: str) -> str:
    if name not in sample or sample[name] is None:
        raise ValueError(f"{name} is required")
    value = str(sample[name]).strip()
    if not value:
        raise ValueError(f"{name} must not be empty")
    return value


def _direction(sample: dict[str, Any]) -> str:
    value = str(sample.get("direction", sample.get("side", ""))).strip().upper()
    if value not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL")
    return value


def _reconnect(sample: dict[str, Any]) -> str:
    value = sample.get("reconnect")
    if type(value) is bool:
        return "true" if value else "false"
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower()
    raise ValueError("reconnect must be a boolean")


def _observation(sample: dict[str, Any]) -> dict[str, Any]:
    """Validate and derive one observation; no partial result is emitted."""
    dimensions = {
        "instrument": _dimension(sample, "instrument"),
        "horizon": _dimension(sample, "horizon"),
        "volatility": _dimension(sample, "volatility"),
        "inventory": _dimension(sample, "inventory"),
        "direction": _direction(sample),
        "reconnect": _reconnect(sample),
    }
    values = {name: _number(sample, name) for name in _NUMERIC}
    if any(values[name] <= 0 for name in ("entry_mid", "horizon_mid", "entry_execution_price", "flatten_execution_price", "quantity")):
        raise ValueError("prices and quantity must be positive")
    if values["maker_fee"] < 0 or values["flatten_fee"] < 0:
        raise ValueError("fees must be non-negative")
    side = dimensions["direction"]
    # Signed directional markout: positive is favorable to the entered side.
    markout = ((values["horizon_mid"] - values["entry_mid"]) if side == "BUY"
               else (values["entry_mid"] - values["horizon_mid"])) / values["entry_mid"] * 10_000.0
    entry_deviation = ((values["entry_execution_price"] - values["entry_mid"]) if side == "BUY"
                       else (values["entry_mid"] - values["entry_execution_price"])) / values["entry_mid"] * 10_000.0
    # Preserve the common directional execution convention for both legs:
    # BUY execution above its reference (or SELL below it) is positive.
    flatten_deviation = ((values["flatten_execution_price"] - values["horizon_mid"]) if side == "BUY"
                         else (values["horizon_mid"] - values["flatten_execution_price"])) / values["horizon_mid"] * 10_000.0
    gross = ((values["flatten_execution_price"] - values["entry_execution_price"]) if side == "BUY"
             else (values["entry_execution_price"] - values["flatten_execution_price"])) * values["quantity"]
    return {
        **dimensions,
        "maker_entry_bps": -entry_deviation,
        "adverse_selection_markout_bps": min(markout, 0.0),
        "entry_execution_deviation_bps": entry_deviation,
        "flatten_execution_deviation_bps": flatten_deviation,
        "maker_fee": values["maker_fee"],
        "flatten_fee": values["flatten_fee"],
        "funding": values["funding"],
        "realized_net": gross - values["maker_fee"] - values["flatten_fee"] + values["funding"],
    }


def _component(total: float, count: int) -> dict[str, float]:
    return {"total_bps": total, "mean_bps": total / count}


def summarize_fee_adjusted_attribution(samples: Iterable[dict[str, Any]]) -> dict[str, Any]:
    observations = [_observation(sample) for sample in samples]
    if not observations:
        raise ValueError("attribution samples must not be empty")
    buckets: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for observation in observations:
        buckets[tuple(observation[name] for name in GROUP_BY)].append(observation)
    groups = []
    for key, items in sorted(buckets.items()):
        count = len(items)
        total = lambda name: sum(item[name] for item in items)
        groups.append({
            **dict(zip(GROUP_BY, key)),
            "count": count,
            "maker_entry": _component(total("maker_entry_bps"), count),
            "adverse_selection_markout": _component(total("adverse_selection_markout_bps"), count),
            "entry_execution_deviation": _component(total("entry_execution_deviation_bps"), count),
            "flatten_execution_deviation": _component(total("flatten_execution_deviation_bps"), count),
            "maker_fees": total("maker_fee"),
            "flatten_fees": total("flatten_fee"),
            "funding": total("funding"),
            "realized_net": total("realized_net"),
        })
    return {
        "count": len(observations),
        "group_by": list(GROUP_BY),
        "groups": groups,
        "by_group": {"|".join(group[name] for name in GROUP_BY): group for group in groups},
    }


def build_receipt(samples: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Wrap an aggregation in a provenance-labelled local receipt."""
    return {
        "receipt_type": "fee_adjusted_attribution",
        "evidence_boundary": "local deterministic accounting only; no venue, Testnet, or production evidence",
        "schema_version": 1,
        "group_by": list(GROUP_BY),
        "attribution": summarize_fee_adjusted_attribution(samples),
    }
