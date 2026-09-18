from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "overnight_lattice_progress.py"


def load_module():
    spec = importlib.util.spec_from_file_location("overnight_progress_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_run_phase_has_single_preflight_owner_inside_runner(monkeypatch, tmp_path):
    module = load_module()
    calls: list[str] = []

    monkeypatch.setattr(module, "EVIDENCE", tmp_path)
    monkeypatch.setattr(module, "remote_clean", lambda _module, _key, _secret, label: calls.append(f"cleanup:{label}") or True)

    def fake_run(*args, **kwargs):
        calls.append("runner")
        assert kwargs["env"]["LATTICE_BINANCE_REQUEST_BUDGET"] == "20"
        return subprocess.CompletedProcess(args[0], 0)

    monkeypatch.setattr(module.subprocess, "run", fake_run)

    assert module.run_phase(module, "key", "secret", "single-owner", {"TEST": "1"}) is False
    assert calls == ["runner"]


def test_run_phase_does_not_take_over_cleanup_after_runner_crash(monkeypatch, tmp_path):
    module = load_module()
    calls = []
    monkeypatch.setattr(module, "EVIDENCE", tmp_path)
    monkeypatch.setattr(module, "remote_clean", lambda *_args: calls.append("unsafe-cleanup") or True)
    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(args[0], 1))
    assert module.run_phase(module, "key", "secret", "crashed", {}) is False
    assert calls == []


def test_import_does_not_load_credentials_or_start_phases(monkeypatch):
    spec = importlib.util.spec_from_file_location("overnight_import_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "run_phase")


def test_main_checks_operator_clearance_before_loading_runner(monkeypatch):
    module = load_module()
    calls = []

    def blocked():
        calls.append("clearance")
        raise RuntimeError("manual quarantine active")

    monkeypatch.setattr(module, "ensure_recovery_clearance", blocked)
    monkeypatch.setattr(module, "load_runner", lambda: (_ for _ in ()).throw(AssertionError("runner loaded before clearance")))

    try:
        module.main()
    except RuntimeError as error:
        assert str(error) == "manual quarantine active"
    else:
        raise AssertionError("main unexpectedly proceeded without clearance")
    assert calls == ["clearance"]


def test_standalone_runner_reaches_quarantine_gate_without_network():
    completed = subprocess.run(
        [str(ROOT / ".venv-nt-rc4" / "bin" / "python"), str(SCRIPT)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode != 0
    assert "manual quarantine is active" in completed.stderr
