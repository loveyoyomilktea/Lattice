#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import ast
import uuid
from decimal import Decimal
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.binance_rest_safety import ensure_not_blocked

EVIDENCE = ROOT / "evidence"
PYTHON = ROOT / ".venv-nt-rc4" / "bin" / "python"
RUNNER = ROOT / "scripts" / "nt_rc4_formal_testnet_multisymbol.py"
SYMBOLS = "BTCUSDT,ETHUSDT,SOLUSDT"
QTY = "BTCUSDT=0.001,ETHUSDT=0.01,SOLUSDT=1"


def load_runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("lattice_runner", RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load lattice runner")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def ensure_recovery_clearance() -> None:
    """Require explicit local quarantine clearance before recovery setup."""
    ensure_not_blocked()


def remote_clean(module: ModuleType, key: str, secret: str, label: str) -> bool:
    lifecycle_id = os.environ.get("LATTICE_LIFECYCLE_ID", "")
    owner_token = os.environ.get("LATTICE_OWNER_TOKEN", "")
    lease = {"lifecycle_id": lifecycle_id, "owner_token": owner_token, "lease_valid": True}
    result = module.cleanup_remote(key, secret, lifecycle_id, owner_token, lease)
    (EVIDENCE / f"overnight-{label}-cleanup.json").write_text(json.dumps(result, indent=2) + "\n")
    return bool(result.get("remote_terminal_clean"))


def runner_cleanup_receipt(log: Path) -> dict[str, object] | None:
    """Read the runner-owned terminal receipt without issuing another readback."""
    try:
        lines = log.read_text(errors="replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        candidate = line.strip().lstrip("\x1b[0m")
        if candidate.startswith("{'phase': 'L10.11 remote terminal cleanup'"):
            try:
                value = ast.literal_eval(candidate)
            except (SyntaxError, ValueError):
                return None
            return value if isinstance(value, dict) else None
    return None


def run_phase(module: ModuleType, key: str, secret: str, label: str, extra: dict[str, str], timeout_s: int = 360) -> bool:
    # The child runner owns the sole preflight for this execution phase.
    env = os.environ.copy()
    lifecycle_id = uuid.uuid4().hex[:12]
    owner_token = uuid.uuid4().hex[:12]
    env.update({"LATTICE_TESTNET_SYMBOLS": SYMBOLS, "LATTICE_TESTNET_ENTRY_QTY_MAP": QTY, "LATTICE_TESTNET_INSIDE_SPREAD": "1", "LATTICE_BINANCE_REQUEST_BUDGET": "20", "LATTICE_LIFECYCLE_ID": lifecycle_id, "LATTICE_OWNER_TOKEN": owner_token, **extra})
    log = EVIDENCE / f"overnight-{label}.log"
    timed_out = False
    with log.open("w") as handle:
        try:
            completed = subprocess.run([str(PYTHON), str(RUNNER)], cwd=ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            completed = None
    receipt = runner_cleanup_receipt(log) if completed is not None and completed.returncode == 0 else None
    if receipt is not None and receipt.get("lifecycle_id") == lifecycle_id and receipt.get("owner_token") == owner_token and receipt.get("lease_valid") is True and receipt.get("remote_terminal_clean") is True:
        clean = True
    else:
        # A crashed/malformed child has no proof of ownership. Never takeover
        # with an account-wide cleanup; leave the phase fail-closed.
        clean = False
    exit_code = None if completed is None else completed.returncode
    status = {"phase": label, "runner_exit_code": exit_code, "timed_out": timed_out, "remote_terminal_clean": clean, "status": "PASS" if exit_code == 0 and clean else "FAIL_CLOSED"}
    (EVIDENCE / f"overnight-{label}-status.json").write_text(json.dumps(status, indent=2) + "\n")
    return exit_code == 0 and clean


def main() -> int:
    ensure_recovery_clearance()
    module = load_runner()
    key, secret = module.load_credentials()
    phases = [
        ("precision-lifecycle", {"LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES": "20", "LATTICE_TESTNET_FLATTEN_DELAY_QUOTES": "5"}),
        ("h100-cohort", {"LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES": "1000", "LATTICE_TESTNET_FLATTEN_DELAY_QUOTES": "100"}),
        ("reconnect-cohort", {"LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES": "1000", "LATTICE_TESTNET_FLATTEN_DELAY_QUOTES": "100", "LATTICE_TESTNET_RECONNECT_AFTER_ENTRY": "1", "LATTICE_TESTNET_RECONNECT_ENDPOINT": "trading", "LATTICE_TESTNET_RECONNECT_COUNT": "1"}),
    ]
    results = []
    for label, extra in phases:
        ok = run_phase(module, key, secret, label, extra)
        results.append({"phase": label, "ok": ok})
        if not ok:
            break
    (EVIDENCE / "overnight-progress-summary.json").write_text(json.dumps({"results": results, "production": "NOT_READY", "default_quote_change": "BLOCKED"}, indent=2) + "\n")
    print(json.dumps({"results": results}, sort_keys=True))
    return 0 if all(item["ok"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
