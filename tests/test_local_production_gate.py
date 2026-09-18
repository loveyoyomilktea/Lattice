import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "local_production_gate.py"
CONFIG = ROOT / "deploy" / "local-production" / "config" / "production-like.json"


def run_cli(*args):
    return subprocess.run([sys.executable, str(CLI), *map(str, args)], cwd=ROOT, text=True, capture_output=True)


def test_control_defaults_tripped_and_check_is_local_fail_closed(tmp_path):
    control = tmp_path / "control"
    result = run_cli("init-control", "--control-dir", control)
    assert result.returncode == 0
    assert (control / "KILL_SWITCH").read_text() == "TRIPPED\n"

    result = run_cli("check", "--config", CONFIG, "--control-dir", control)
    assert result.returncode == 0
    assert json.loads(result.stdout)["trading_enabled"] is False
    assert json.loads(result.stdout)["production_readiness"] == "NOT_READY"


def test_clear_is_explicit_but_check_refuses_armed_local_state(tmp_path):
    control = tmp_path / "control"
    assert run_cli("init-control", "--control-dir", control).returncode == 0
    result = run_cli("clear", "--control-dir", control, "--acknowledge", "LOCAL_ONLY_NOT_PRODUCTION")
    assert result.returncode == 0
    assert (control / "KILL_SWITCH").read_text() == "CLEAR\n"
    denied = run_cli("check", "--config", CONFIG, "--control-dir", control)
    assert denied.returncode == 2
    assert "DENY" in denied.stderr


def test_symlink_kill_switch_is_denied(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    target = tmp_path / "target"
    target.write_text("TRIPPED\n")
    (control / "KILL_SWITCH").symlink_to(target)
    result = run_cli("check", "--config", CONFIG, "--control-dir", control)
    assert result.returncode == 2
    assert "DENY" in result.stderr
