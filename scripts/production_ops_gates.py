"""Local-only contracts for production operations evidence.

These validators inspect local configuration/receipts only. They never perform
network I/O, load credentials, start services, or submit orders.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any


class ContractGateError(ValueError):
    """A local operations contract is incomplete or unsafe."""


def _finite_number(value: object, name: str, *, non_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractGateError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result) or (non_negative and result < 0):
        raise ContractGateError(f"{name} must be a finite non-negative number" if non_negative else f"{name} must be finite")
    return result


def validate_metrics_contract(receipt: object) -> dict[str, object]:
    """Require bounded local stability metrics and an explicit receipt boundary."""
    if not isinstance(receipt, dict):
        raise ContractGateError("metrics receipt must be an object")
    required = ("completed_runs", "failed_runs", "callback_latency_p50_seconds", "callback_latency_p99_seconds", "rss_max_bytes", "reconnect_recoveries", "reconciliation_failures")
    if any(key not in receipt for key in required):
        raise ContractGateError("metrics receipt is incomplete")
    for key in required:
        _finite_number(receipt[key], key, non_negative=True)
    if type(receipt["completed_runs"]) is not int or receipt["completed_runs"] < 1:
        raise ContractGateError("completed_runs must be a positive integer")
    if type(receipt["failed_runs"]) is not int or receipt["failed_runs"] != 0:
        raise ContractGateError("failed_runs must be zero")
    if receipt["reconciliation_failures"] != 0:
        raise ContractGateError("reconciliation failures must be zero")
    if receipt.get("venue_connected") is not False or type(receipt.get("orders_submitted")) is not int or receipt["orders_submitted"] != 0:
        raise ContractGateError("metrics receipt must remain local and order-free")
    if receipt.get("production_readiness") != "NOT_READY":
        raise ContractGateError("metrics receipt must declare NOT_READY")
    return {"valid": True, "scope": "local-only", "production_readiness": "NOT_READY"}


def validate_rollback_contract(contract: object) -> dict[str, object]:
    """Require a local, explicit rollback receipt and two distinct releases."""
    if not isinstance(contract, dict):
        raise ContractGateError("rollback contract must be an object")
    receipt = Path(str(contract.get("rollback_receipt", "")))
    if receipt.is_symlink() or not receipt.is_file():
        raise ContractGateError("rollback receipt must be a regular file")
    current = Path(str(contract.get("current_release", "")))
    previous = Path(str(contract.get("previous_release", "")))
    if not current.is_dir() or not previous.is_dir():
        raise ContractGateError("current and previous releases must exist")
    if current.resolve() == previous.resolve():
        raise ContractGateError("current and previous releases must be distinct")
    marker = contract.get("receipt_marker")
    if not isinstance(marker, str) or not marker or receipt.read_text() != marker + "\n":
        raise ContractGateError("rollback receipt marker is not explicit")
    return {"valid": True, "current_release": str(current), "previous_release": str(previous), "production_readiness": "NOT_READY"}


def validate_least_privilege_contract(contract: object) -> dict[str, object]:
    """Validate a declared API permission boundary without contacting a provider."""
    if not isinstance(contract, dict):
        raise ContractGateError("least-privilege contract must be an object")
    required = ("account_namespace", "key_id", "permissions", "withdrawals_disabled", "credential_path")
    if any(not isinstance(contract.get(key), str) or not contract[key].strip() for key in required[:2] + required[4:]):
        raise ContractGateError("least-privilege identity/path fields are incomplete")
    permissions = contract.get("permissions")
    if not isinstance(permissions, list) or not permissions or any(not isinstance(item, str) or not item.strip() for item in permissions):
        raise ContractGateError("least-privilege permissions must be a non-empty list")
    if len(set(permissions)) != len(permissions):
        raise ContractGateError("least-privilege permissions must not contain duplicates")
    if contract.get("withdrawals_disabled") is not True:
        raise ContractGateError("withdrawals must be explicitly disabled")
    forbidden = {"withdraw", "withdrawals", "transfer", "universal_transfer"}
    if forbidden.intersection(item.lower() for item in permissions):
        raise ContractGateError("least-privilege permissions contain a forbidden fund-transfer capability")
    return {
        "valid": True,
        "scope": "declared-local-contract; provider/IAM readback required",
        "account_namespace": contract["account_namespace"],
        "withdrawals_disabled": True,
        "production_readiness": "NOT_READY",
    }


def validate_release_artifact_contract(contract: object) -> dict[str, object]:
    """Validate a local immutable release receipt and pinned dependency evidence."""
    if not isinstance(contract, dict):
        raise ContractGateError("release artifact contract must be an object")
    for key in ("revision", "artifact_sha256", "artifact_path", "lockfile_path"):
        if not isinstance(contract.get(key), str) or not contract[key].strip():
            raise ContractGateError(f"release artifact field {key} is incomplete")
    if len(contract["artifact_sha256"]) != 64 or any(c not in "0123456789abcdef" for c in contract["artifact_sha256"].lower()):
        raise ContractGateError("release artifact SHA-256 is invalid")
    artifact = Path(contract["artifact_path"])
    lockfile = Path(contract["lockfile_path"])
    if artifact.is_symlink() or not artifact.is_file():
        raise ContractGateError("release artifact must be a regular file")
    if lockfile.is_symlink() or not lockfile.is_file():
        raise ContractGateError("release lockfile must be a regular file")
    if contract.get("clean_worktree") is not True:
        raise ContractGateError("release must identify a clean worktree")
    if contract.get("credentials_embedded") is not False:
        raise ContractGateError("release must declare credentials absent")
    return {
        "valid": True,
        "scope": "local artifact/lockfile integrity; deployment verification required",
        "revision": contract["revision"],
        "production_readiness": "NOT_READY",
    }


def validate_canary_contract(contract: object) -> dict[str, object]:
    """Require a restricted read-only canary with manual rollback controls."""
    if not isinstance(contract, dict):
        raise ContractGateError("canary contract must be an object")
    if contract.get("mode") != "READ_ONLY":
        raise ContractGateError("canary must be read-only")
    universe = contract.get("universe")
    if not isinstance(universe, list) or not universe or any(not isinstance(x, str) or not x.strip() for x in universe):
        raise ContractGateError("canary universe must be restricted and non-empty")
    if len(set(universe)) != len(universe):
        raise ContractGateError("canary universe must not contain duplicates")
    _finite_number(contract.get("risk_budget"), "risk_budget", non_negative=True)
    if contract["risk_budget"] <= 0:
        raise ContractGateError("risk_budget must be positive")
    if contract.get("post_only") is not True:
        raise ContractGateError("canary must enforce post-only")
    if contract.get("reduce_only_flatten_exception") is not True:
        raise ContractGateError("canary must declare reduce-only flatten exception")
    if contract.get("manual_approval") is not True:
        raise ContractGateError("manual approval is required")
    if not isinstance(contract.get("rollback_receipt"), str) or not contract["rollback_receipt"].strip():
        raise ContractGateError("canary requires rollback receipt")
    return {"valid": True, "universe_size": len(universe), "production_readiness": "NOT_READY"}
