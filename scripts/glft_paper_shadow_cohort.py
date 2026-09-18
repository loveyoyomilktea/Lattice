"""Offline, deterministic A&S versus stationary-GLFT Paper/Shadow cohort.

This module deliberately accepts frozen observations only.  It never imports a
venue client and the stationary overlay is reported as SHADOW_ONLY.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

STRATIFICATION_FIELDS = (
    "instrument", "horizon_ms", "volatility_regime", "inventory_regime", "direction", "reconnect_mode",
)
VARIANTS = ("as_only", "as_stationary_glft")
_VOL_PENALTY = {"low": 0.25, "medium": 0.50, "high": 0.75}


def _finite(value: Any, label: str, positive: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be finite") from exc
    if not math.isfinite(number) or (positive and number <= 0):
        raise ValueError(f"{label} must be {'positive and ' if positive else ''}finite")
    return number


def _new_metrics() -> dict[str, Any]:
    return {
        "maker_entry": {"fills": 0, "total_bps": 0.0},
        "adverse_selection": {"fills": 0, "total_bps": 0.0},
        "entry_deviation": {"fills": 0, "total_bps": 0.0},
        "flatten_deviation": {"fills": 0, "total_bps": 0.0},
        "fees": {"maker": 0.0, "flatten": 0.0},
        "funding": 0.0,
        "realized_net": 0.0,
    }


def _add_bps(metric: dict[str, Any], value: float) -> None:
    metric["fills"] += 1
    metric["total_bps"] += value


def _case_metrics(case: dict[str, Any], variant: str) -> dict[str, Any]:
    direction = str(case["direction"])
    if direction not in {"BUY", "SELL"}:
        raise ValueError("direction must be BUY or SELL")
    mid = _finite(case["entry_mid"], "entry_mid", True)
    reservation = _finite(case["as_reservation"], "as_reservation")
    half_spread = _finite(case["half_spread"], "half_spread", True)
    trade = _finite(case["trade_price"], "trade_price", True)
    horizon = _finite(case["horizon_mid"], "horizon_mid", True)
    qty = _finite(case["quantity"], "quantity", True)
    inventory = _finite(case["inventory"], "inventory")
    if variant == "as_stationary_glft":
        regime = str(case["volatility_regime"])
        if regime not in _VOL_PENALTY:
            raise ValueError("volatility_regime is unsupported")
        # Stationary inventory penalty: lower reservation for long inventory,
        # raise it for short inventory. It is intentionally not finite-horizon.
        reservation -= _VOL_PENALTY[regime] * inventory
    quote = reservation - half_spread if direction == "BUY" else reservation + half_spread
    filled = trade <= quote if direction == "BUY" else trade >= quote
    metrics = _new_metrics()
    if not filled:
        return metrics
    flatten = _finite(case.get("flatten_execution_price", horizon), "flatten_execution_price", True)
    maker_rate = _finite(case["maker_fee_rate"], "maker_fee_rate")
    flatten_rate = _finite(case["flatten_fee_rate"], "flatten_fee_rate")
    funding = _finite(case["funding"], "funding")
    sign = 1.0 if direction == "BUY" else -1.0
    maker_entry_bps = sign * (mid - trade) / mid * 10_000.0
    adverse_bps = max(0.0, sign * (trade - horizon) / trade * 10_000.0)
    entry_dev_bps = sign * (trade - quote) / mid * 10_000.0
    flatten_dev_bps = sign * (flatten - horizon) / horizon * 10_000.0
    maker_fee = trade * qty * maker_rate
    flatten_fee = flatten * qty * flatten_rate
    realized = sign * (flatten - trade) * qty - maker_fee - flatten_fee + funding
    _add_bps(metrics["maker_entry"], maker_entry_bps)
    _add_bps(metrics["adverse_selection"], adverse_bps)
    _add_bps(metrics["entry_deviation"], entry_dev_bps)
    _add_bps(metrics["flatten_deviation"], flatten_dev_bps)
    metrics["fees"] = {"maker": maker_fee, "flatten": flatten_fee}
    metrics["funding"] = funding
    metrics["realized_net"] = realized
    return metrics


def run_glft_cohort(cases: list[dict[str, Any]]) -> dict[str, Any]:
    if not cases:
        raise ValueError("GLFT cohort must not be empty")
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for case in cases:
        try:
            key = tuple(case[field] for field in STRATIFICATION_FIELDS)
            qty = _finite(case["quantity"], "quantity", True)
            inventory = abs(_finite(case["inventory"], "inventory"))
            max_inventory = _finite(case["max_inventory"], "max_inventory", True)
            max_notional = _finite(case["max_notional"], "max_notional", True)
            entry_mid = _finite(case["entry_mid"], "entry_mid", True)
        except KeyError as exc:
            raise ValueError("stratification fields are incomplete") from exc
        if any(value is None or value == "" for value in key):
            raise ValueError("stratification fields are invalid")
        if inventory + qty > max_inventory or (inventory + qty) * entry_mid > max_notional:
            raise ValueError("risk limit would be exceeded")
        groups.setdefault(key, []).append(case)
    output = []
    for key in sorted(groups, key=lambda values: tuple(str(v) for v in values)):
        members = groups[key]
        output.append({
            "strata": dict(zip(STRATIFICATION_FIELDS, key)),
            "paired_cases": len(members),
            "as_only": _aggregate(members, "as_only"),
            "as_stationary_glft": _aggregate(members, "as_stationary_glft"),
        })
    return {
        "status": "PAPER_SHADOW_RESEARCH_ONLY", "candidate_mode": "SHADOW_ONLY",
        "default_quote_impact": False, "network_access": False,
        "stratification_fields": list(STRATIFICATION_FIELDS), "groups": output,
        "promotion_status": "RESEARCH_ONLY",
        "evidence_boundary": "local deterministic Paper/Shadow cohort only; no venue, Testnet, or production evidence",
    }


def _aggregate(cases: list[dict[str, Any]], variant: str) -> dict[str, Any]:
    out = _new_metrics()
    for case in cases:
        metrics = _case_metrics(case, variant)
        for name in ("maker_entry", "adverse_selection", "entry_deviation", "flatten_deviation"):
            out[name]["fills"] += metrics[name]["fills"]
            out[name]["total_bps"] += metrics[name]["total_bps"]
        out["fees"]["maker"] += metrics["fees"]["maker"]
        out["fees"]["flatten"] += metrics["fees"]["flatten"]
        out["funding"] += metrics["funding"]
        out["realized_net"] += metrics["realized_net"]
    return out


def write_glft_receipt(result: dict[str, Any], path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return destination
