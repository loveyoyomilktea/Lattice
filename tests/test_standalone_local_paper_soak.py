import json
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "local_paper_soak.py"


def test_local_paper_soak_runs_from_repository_root_without_pythonpath():
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--iterations", "1"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    receipt = json.loads(result.stdout.strip().splitlines()[-1])
    assert receipt["status"] == "PASS_LOCAL_PAPER_SOAK_RECEIPT_ONLY"
    assert receipt["iterations"] == 1
    assert receipt["venue_connected"] is False
    assert receipt["orders_submitted"] == 0
    assert receipt["callback_latency_p50_seconds"] >= 0
    assert receipt["callback_latency_p99_seconds"] >= receipt["callback_latency_p50_seconds"]
    assert receipt["rss_max_bytes"] > 0
    assert receipt["reconnect_recoveries"] == 0
    assert receipt["reconciliation_failures"] == 0
