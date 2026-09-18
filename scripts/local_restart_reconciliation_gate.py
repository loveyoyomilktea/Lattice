"""Local restart/reconciliation supervisor gate; never connects to a venue."""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = [
    "--test",
    "state_machine",
    "--test",
    "remote_reconciliation",
    "--test",
    "reconciliation",
    "--test",
    "universe_coordinator",
]


def run_gate() -> dict[str, object]:
    started = time.monotonic()
    completed = subprocess.run(
        ["cargo", "test", "-p", "lattice-lifecycle", *TESTS],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    output = f"{completed.stdout}\n{completed.stderr}"
    passed = sum(int(value) for value in re.findall(r"test result: ok\. (\d+) passed", output))
    failed = sum(int(value) for value in re.findall(r"test result: FAILED\. (\d+) passed", output))
    test_names = re.findall(r"test ([A-Za-z0-9_]+) \.\.\. ok", output)
    required = {
        "atomic_snapshot_round_trip": "atomic_snapshot_write_round_trips",
        "orphan_tmp_not_adopted": "does_not_adopt_orphaned",
        "malformed_batch_rejected_without_partial_restore": "decodes_complete_batch",
        "foreign_state_keeps_reconciliation_closed": "returns_closed_runtime_for_foreign_remote_state",
        "nonzero_position_keeps_reconciliation_closed": "nonzero_remote_position_keeps_reconciliation_closed",
        "mode_mismatch_fails_closed": "mode_aware_restore_rejects_mismatch",
        "disconnect_or_sequence_failure_closes_gate": "any_disconnect_or_sequence_failure_closes_gate",
        "universe_remove_requires_draining_and_reconciliation": "coordinator_drains_then_removes_only_after_clean_reconciliation",
    }
    scenarios = {name: any(fragment in test_name for test_name in test_names) for name, fragment in required.items()}
    all_scenarios = all(scenarios.values())
    status = "PASS_LOCAL_RESTART_RECONCILIATION_SUPERVISOR_GATE" if completed.returncode == 0 and failed == 0 and all_scenarios else "BLOCKED"
    return {
        "status": status,
        "returncode": completed.returncode,
        "tests_passed": passed,
        "tests_failed": failed,
        "elapsed_seconds": time.monotonic() - started,
        "scenarios": scenarios,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "local Rust lifecycle/reconciliation tests only; not NT LiveNode, venue, Testnet, or production evidence",
    }


if __name__ == "__main__":
    result = run_gate()
    path = ROOT / "evidence" / "LOCAL-RESTART-RECONCILIATION-SUPERVISOR-latest.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["status"].startswith("PASS") else 1)
