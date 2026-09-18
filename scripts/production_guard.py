"""Local production configuration and kill-switch guard.

This module only validates configuration. It never connects to a venue or
submits orders. Production is denied unless all explicit gates are present.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.production_ops_gates import (
    ContractGateError,
    validate_canary_contract,
    validate_metrics_contract,
    validate_rollback_contract,
)



class ProductionGuardError(RuntimeError):
    """Fail-closed production configuration error."""


def validate_account_isolation(config: dict[str, Any]) -> dict[str, object]:
    """Require distinct account, credential, and venue boundaries for Testnet/production."""
    required = (
        "testnet_account",
        "production_account",
        "testnet_credentials",
        "production_credentials",
        "testnet_base_url",
        "production_base_url",
    )
    if any(not isinstance(config.get(key), str) or not config[key].strip() for key in required):
        raise ProductionGuardError("account isolation fields are incomplete")
    if config["testnet_account"] == config["production_account"]:
        raise ProductionGuardError("account namespace must be distinct")
    if config["testnet_credentials"] == config["production_credentials"]:
        raise ProductionGuardError("credential path must be distinct")
    if config["testnet_base_url"] == config["production_base_url"]:
        raise ProductionGuardError("venue URL must be distinct")
    if not config["testnet_account"].startswith("TESTNET-"):
        raise ProductionGuardError("Testnet account must use TESTNET- isolation namespace")
    if not config["production_account"].startswith("PROD-"):
        raise ProductionGuardError("production account must use PROD- isolation namespace")
    return {
        "isolated": True,
        "account_namespace_distinct": True,
        "credential_path_distinct": True,
        "venue_url_distinct": True,
    }
def validate_production_readiness(
    config: dict[str, Any],
    control_dir: str | Path,
    metrics: object,
    canary: object,
    rollback: object,
) -> dict[str, object]:
    """Aggregate local gates without turning local evidence into authorization."""
    if config.get("environment") != "PRODUCTION":
        raise ProductionGuardError("environment must be PRODUCTION")
    try:
        metric_result = validate_metrics_contract(metrics.get("metrics", metrics) if isinstance(metrics, dict) else metrics)
        isolation = validate_account_isolation(config)
        runtime = validate_runtime_config(config, control_dir)
        canary_result = validate_canary_contract(canary)
        rollback_result = validate_rollback_contract(rollback)
    except (ContractGateError, ProductionGuardError) as exc:
        raise ProductionGuardError(f"production readiness gate failed: metrics/canary/rollback: {exc}") from exc
    return {
        "allowed": runtime["allowed"],
        "production_readiness": "NOT_READY",
        "venue_connected": False,
        "orders_submitted": 0,
        "account_isolation": isolation,
        "metrics": metric_result,
        "canary": canary_result,
        "rollback": rollback_result,
        "reason": "local contracts pass; production authorization remains external",
    }


def validate_runtime_config(config: dict[str, Any], control_dir: str | Path) -> dict[str, object]:
    environment = config.get("environment")
    if environment != "PRODUCTION":
        if config.get("production_enabled"):
            raise ProductionGuardError("environment must be PRODUCTION when production_enabled")
        return {"allowed": False, "environment": environment, "reason": "non_production"}
    if config.get("production_enabled") is not True:
        raise ProductionGuardError("production_enabled must be explicitly true")
    if config.get("canary") is not True:
        raise ProductionGuardError("production requires canary=true")
    if not str(config.get("api_account", "")).startswith("PROD-"):
        raise ProductionGuardError("production API account must use PROD- isolation namespace")
    switch = Path(control_dir) / "KILL_SWITCH_CLEAR"
    if switch.is_symlink() or not switch.is_file() or switch.read_text().strip() != "CLEAR":
        if switch.is_symlink():
            raise ProductionGuardError("kill switch must be a regular file")
        raise ProductionGuardError("kill switch is not explicitly clear")
    return {
        "allowed": True,
        "environment": "PRODUCTION",
        "canary": True,
        "api_account": config["api_account"],
        "normal_order_policy": "post_only_maker_only",
        "flatten_policy": "reduce_only_taker_exception_only",
    }
