"""Track 4 regression checks for evidence and checkpoint semantics."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"


def _walk(value: Any, path: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else key
            yield from _walk(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk(child, f"{path}[{index}]")
    else:
        yield path, value


def test_pass_receipts_do_not_hide_incomplete_lifecycle_or_failed_exit():
    """A top-level PASS must not contradict its own lifecycle facts."""
    violations = []
    for receipt in sorted(EVIDENCE.glob("*.json")):
        data = json.loads(receipt.read_text())
        if data.get("status") != "PASS":
            continue
        for path, value in _walk(data):
            if path.endswith("position_closed") and value is False:
                violations.append(f"{receipt.name}:{path}=false")
            if path.endswith(("runner_exit_code", "node_exit_code")) and value != 0:
                violations.append(f"{receipt.name}:{path}={value}")
    assert violations == [], "PASS receipt contradicts lifecycle evidence: " + ", ".join(violations)


def test_checkpoint_and_handoff_keep_production_not_ready_and_references_intact():
    """Status claims stay bounded and every nested evidence reference exists."""
    state_files = sorted(
        p
        for p in EVIDENCE.glob("PROJECT-LATTICE-*.json")
        if "HANDOFF" in p.name or "CHECKPOINT" in p.name
    )
    assert state_files
    for state_file in state_files:
        data = json.loads(state_file.read_text())
        assert data.get("production_readiness") == "NOT_READY", state_file.name
        for path, value in _walk(data):
            if isinstance(value, str) and value.startswith("evidence/"):
                referenced = ROOT / value
                assert referenced.is_file(), f"{state_file.name}:{path} -> {value}"
                if referenced.suffix == ".json":
                    json.loads(referenced.read_text())
