import json
import os
from pathlib import Path

from scripts.evidence_integrity_check import validate_handoff


def test_validate_handoff_detects_missing_evidence(tmp_path):
    handoff = {"production_readiness": "NOT_READY", "completed_recent_gates": [{"evidence": "missing.json"}]}
    result = validate_handoff(handoff, tmp_path)
    assert result["valid"] is False
    assert "missing_evidence" in result["errors"]


def test_validate_handoff_accepts_valid_evidence(tmp_path):
    evidence = tmp_path / "ok.json"
    evidence.write_text(json.dumps({"status": "PASS"}))
    handoff = {"production_readiness": "NOT_READY", "completed_recent_gates": [{"evidence": "ok.json"}]}
    result = validate_handoff(handoff, tmp_path)
    assert result["valid"] is True
    assert result["evidence_files"] == 1


def test_validate_handoff_rejects_parent_escape(tmp_path):
    outside = tmp_path.parent / "outside.json"
    outside.write_text(json.dumps({"status": "PASS"}))
    handoff = {"production_readiness": "NOT_READY", "completed_recent_gates": [{"evidence": "../outside.json"}]}
    result = validate_handoff(handoff, tmp_path)
    assert result["valid"] is False
    assert "evidence_path_escape" in result["errors"]


def test_validate_handoff_rejects_absolute_path(tmp_path):
    outside = tmp_path.parent / "outside-absolute.json"
    outside.write_text(json.dumps({"status": "PASS"}))
    handoff = {"production_readiness": "NOT_READY", "completed_recent_gates": [{"evidence": str(outside)}]}
    result = validate_handoff(handoff, tmp_path)
    assert result["valid"] is False
    assert "evidence_path_escape" in result["errors"]


def test_validate_handoff_rejects_symlink_escape(tmp_path):
    outside = tmp_path.parent / "outside-symlink.json"
    outside.write_text(json.dumps({"status": "PASS"}))
    link = tmp_path / "linked.json"
    try:
        link.symlink_to(outside)
    except OSError:
        return
    handoff = {"production_readiness": "NOT_READY", "completed_recent_gates": [{"evidence": "linked.json"}]}
    result = validate_handoff(handoff, tmp_path)
    assert result["valid"] is False
    assert "evidence_path_escape" in result["errors"]
