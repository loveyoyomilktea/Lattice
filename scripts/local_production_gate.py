"""Offline deployment and operations gates for the production-like skeleton.

This CLI only reads/writes local files. It never reads credential contents, uses
network I/O, starts systemd, changes symlinks, or submits orders.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.local_watchdog import validate_watchdog_contract
from scripts.production_ops_gates import (
    ContractGateError,
    validate_canary_contract,
    validate_release_artifact_contract,
    validate_rollback_contract,
)

TRIPPED = "TRIPPED\n"
CLEAR = "CLEAR\n"
KILL_SWITCH = "KILL_SWITCH"


def _control_path(control_dir: Path) -> Path:
    return control_dir / KILL_SWITCH


def _write_regular(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ContractGateError(f"refusing symlink control file: {path}")
    path.write_text(content, encoding="ascii")
    os.chmod(path, 0o600)


def _read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ContractGateError(f"regular JSON file required: {path}")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ContractGateError(f"JSON object required: {path}")
    return value


def init_control(control_dir: Path) -> None:
    path = _control_path(control_dir)
    if path.exists() or path.is_symlink():
        raise ContractGateError(f"control already exists: {path}")
    _write_regular(path, TRIPPED)
    print(json.dumps({"status": "TRIPPED", "path": str(path), "trading_enabled": False}))


def set_switch(control_dir: Path, state: str) -> None:
    path = _control_path(control_dir)
    _write_regular(path, state)
    print(json.dumps({"status": state.strip(), "path": str(path), "trading_enabled": False}))


def check(config_path: Path, control_dir: Path) -> None:
    config = _read_json(config_path)
    switch = _control_path(control_dir)
    if switch.is_symlink() or not switch.is_file() or switch.read_text(encoding="ascii") != TRIPPED:
        raise ContractGateError("kill switch must be a regular TRIPPED file for production-like check")
    if config.get("environment") != "PRODUCTION_LIKE":
        raise ContractGateError("config environment must be PRODUCTION_LIKE")
    if config.get("trading_enabled") is not False:
        raise ContractGateError("production-like config must default trading_enabled=false")
    canary = config.get("canary")
    if not isinstance(canary, dict):
        raise ContractGateError("read-only canary contract is missing")
    if canary.get("mode") != "READ_ONLY" or canary.get("post_only") is not True:
        raise ContractGateError("canary must be READ_ONLY and post_only")
    if canary.get("risk_budget") != 0.0:
        raise ContractGateError("shipped canary risk budget must be zero")
    print(json.dumps({"valid": True, "production_readiness": "NOT_READY", "trading_enabled": False, "kill_switch": "TRIPPED", "canary": "READ_ONLY"}))


def watchdog(metrics_path: Path, control_dir: Path) -> None:
    metrics = _read_json(metrics_path)
    result = validate_watchdog_contract(metrics, now=time.time())
    if not result["valid"]:
        raise ContractGateError(str(result))
    if _control_path(control_dir).read_text(encoding="ascii") != TRIPPED:
        raise ContractGateError("watchdog requires kill switch TRIPPED")
    print(json.dumps(result))


def release_check(manifest_path: Path) -> None:
    result = validate_release_artifact_contract(_read_json(manifest_path))
    print(json.dumps(result))


def rollback_check(contract_path: Path) -> None:
    result = validate_rollback_contract(_read_json(contract_path))
    print(json.dumps(result))


def canary_check(config_path: Path) -> None:
    config = _read_json(config_path)
    result = validate_canary_contract(config.get("canary"))
    print(json.dumps(result))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init-control", "status", "trip", "clear"):
        p = sub.add_parser(name)
        p.add_argument("--control-dir", type=Path, required=True)
        if name == "clear":
            p.add_argument("--acknowledge", required=True, choices=["LOCAL_ONLY_NOT_PRODUCTION"])
    p = sub.add_parser("check")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--control-dir", type=Path, required=True)
    p = sub.add_parser("watchdog")
    p.add_argument("--metrics", type=Path, required=True)
    p.add_argument("--control-dir", type=Path, required=True)
    p = sub.add_parser("release-check")
    p.add_argument("--manifest", type=Path, required=True)
    p = sub.add_parser("rollback-check")
    p.add_argument("--contract", type=Path, required=True)
    p = sub.add_parser("canary-check")
    p.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "init-control": init_control(args.control_dir)
        elif args.command == "status":
            path = _control_path(args.control_dir)
            print(json.dumps({"path": str(path), "status": path.read_text(encoding="ascii").strip() if path.is_file() and not path.is_symlink() else "MISSING_OR_UNSAFE"}))
        elif args.command == "trip": set_switch(args.control_dir, TRIPPED)
        elif args.command == "clear": set_switch(args.control_dir, CLEAR)
        elif args.command == "check": check(args.config, args.control_dir)
        elif args.command == "watchdog": watchdog(args.metrics, args.control_dir)
        elif args.command == "release-check": release_check(args.manifest)
        elif args.command == "rollback-check": rollback_check(args.contract)
        elif args.command == "canary-check": canary_check(args.config)
        return 0
    except (ContractGateError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"DENY: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
