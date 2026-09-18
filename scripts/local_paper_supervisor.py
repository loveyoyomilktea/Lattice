"""Local-only Paper/Shadow supervisor receipt; never connects to a venue."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def validate_child_receipt(receipt: object) -> bool:
    """Require every child receipt to prove the local-only execution boundary."""
    if not isinstance(receipt, dict):
        return False
    return receipt.get("venue_connected") is False and (
        type(receipt.get("orders_submitted")) is int
        and receipt.get("orders_submitted") == 0
    )


def summarize_run_metrics(runs: list[dict[str, object]]) -> dict[str, object]:
    latencies = sorted(float(str(run["elapsed_seconds"])) for run in runs)
    completed = sum(1 for run in runs if int(str(run["returncode"])) == 0)
    failed = len(runs) - completed
    if not latencies:
        return {"completed_runs": 0, "failed_runs": 0, "latency_min_seconds": None, "latency_p50_seconds": None, "latency_max_seconds": None, "callback_latency_p50_seconds": None, "callback_latency_p99_seconds": None, "rss_max_bytes": 0, "reconnect_recoveries": 0, "reconciliation_failures": 0}
    callback_p50 = sorted(float(str(run["callback_latency_p50_seconds"])) for run in runs)
    callback_p99 = sorted(float(str(run["callback_latency_p99_seconds"])) for run in runs)
    return {
        "completed_runs": completed,
        "failed_runs": failed,
        "latency_min_seconds": latencies[0],
        "latency_p50_seconds": latencies[(len(latencies) - 1) // 2],
        "latency_max_seconds": latencies[-1],
        "callback_latency_p50_seconds": callback_p50[(len(callback_p50) - 1) // 2],
        "callback_latency_p99_seconds": callback_p99[-1],
        "rss_max_bytes": max(int(str(run["rss_max_bytes"])) for run in runs),
        "reconnect_recoveries": sum(int(str(run["reconnect_recoveries"])) for run in runs),
        "reconciliation_failures": sum(int(str(run["reconciliation_failures"])) for run in runs),
    }


def run_supervised(restarts: int = 3, iterations: int = 2_000) -> dict[str, object]:
    if restarts < 1 or iterations < 1:
        raise ValueError("restarts and iterations must be positive")
    runs: list[dict[str, object]] = []
    started = time.monotonic()
    for index in range(restarts):
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        command = [sys.executable, str(ROOT / "scripts/local_paper_soak.py"), "--iterations", str(iterations)]
        child_started = time.monotonic()
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            input="",
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        record: dict[str, object] = {
            "run": index + 1,
            "returncode": completed.returncode,
            "stdout_present": bool(completed.stdout.strip()),
            "stderr_present": bool(completed.stderr.strip()),
            "elapsed_seconds": time.monotonic() - child_started,
        }
        if completed.returncode == 0:
            # The child receipt is an independent safety boundary, not just telemetry.
            try:
                receipt = json.loads(completed.stdout.strip().splitlines()[-1])
            except (IndexError, json.JSONDecodeError):
                receipt = None
            receipt_valid = validate_child_receipt(receipt)
            record["receipt_valid"] = receipt_valid
            if isinstance(receipt, dict):
                record.update({
                    "status": receipt.get("status"),
                    "iterations": receipt.get("iterations"),
                    "cases_processed": receipt.get("cases_processed"),
                    "orders_submitted": receipt.get("orders_submitted"),
                    "venue_connected": receipt.get("venue_connected"),
                    "callback_latency_p50_seconds": receipt.get("callback_latency_p50_seconds"),
                    "callback_latency_p99_seconds": receipt.get("callback_latency_p99_seconds"),
                    "rss_max_bytes": receipt.get("rss_max_bytes"),
                    "reconnect_recoveries": receipt.get("reconnect_recoveries"),
                    "reconciliation_failures": receipt.get("reconciliation_failures"),
                })
            else:
                record["status"] = "MALFORMED_CHILD_RECEIPT"
        else:
            record["receipt_valid"] = False
            record["status"] = "CHILD_FAILED"
        runs.append(record)
    status = "PASS_LOCAL_SUPERVISED_PAPER_RESTART_RECEIPT_ONLY" if all(
        r["returncode"] == 0 and r.get("receipt_valid") is True for r in runs
    ) else "BLOCKED"
    metrics = summarize_run_metrics(runs)
    return {
        "status": status,
        "metrics": metrics,
        "runs": runs,
        "restart_count": restarts,
        "elapsed_seconds": time.monotonic() - started,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
    }


if __name__ == "__main__":
    output = run_supervised()
    path = ROOT / "evidence" / "LOCAL-SUPERVISED-PAPER-RESTART-latest.json"
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
    raise SystemExit(0 if output["status"].startswith("PASS") else 1)
