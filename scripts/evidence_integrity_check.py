"""Evidence/handoff consistency checker; local filesystem only."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _safe_evidence_path(root: Path, evidence: object) -> Path | None:
    raw = str(evidence)
    relative_name = raw.removeprefix("evidence/")
    relative = Path(relative_name)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    root_resolved = root.resolve()
    candidate = root / relative
    try:
        resolved = candidate.resolve(strict=False)
    except OSError:
        return None
    if not resolved.is_relative_to(root_resolved):
        return None
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            return None
    return candidate


def validate_handoff(handoff: dict[str, Any], evidence_root: str | Path) -> dict[str, object]:
    root = Path(evidence_root)
    errors: list[str] = []
    files = 0
    if handoff.get("production_readiness") == "PASS":
        errors.append("production_status_must_not_be_passed_by_local_checker")
    for gate in handoff.get("completed_recent_gates", []):
        evidence = gate.get("evidence") if isinstance(gate, dict) else None
        if not evidence:
            errors.append("missing_evidence")
            continue
        path = _safe_evidence_path(root, evidence)
        if path is None:
            errors.append("evidence_path_escape")
            continue
        if not path.is_file():
            errors.append("missing_evidence")
            continue
        files += 1
        try:
            json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            errors.append("invalid_evidence_json")
    return {"valid": not errors, "errors": sorted(set(errors)), "evidence_files": files}


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    handoff = json.loads((root / "evidence/PROJECT-LATTICE-HANDOFF-2026-09-13.json").read_text())
    result = validate_handoff(handoff, root / "evidence")
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["valid"] else 1)
