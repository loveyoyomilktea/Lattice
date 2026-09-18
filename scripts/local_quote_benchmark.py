"""Local Rust/PyO3 quote benchmark; no venue or network access."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECEIPT_VERSION = 1
sys.path.insert(0, str(ROOT / "target" / "release"))
import lattice_py


def run_benchmark(iterations: int = 10_000) -> dict[str, object]:
    if iterations < 1:
        raise ValueError("iterations must be positive")
    errors = 0
    post_only = 0
    reduce_only = 0
    started = time.perf_counter()
    for sequence in range(1, iterations + 1):
        try:
            result = lattice_py.compute_quote_plan_with_signals(
                "BTCUSDT-PERP.BINANCE", 100.0, 100.2, 10.0, 12.0, 100.1, 0.1,
                sequence, 0.0, 100.1, 1.0, 0.1, 1.0, 0.01, 1.0,
                0.0002, 0.01, 0.01, 0.0, 0.0, 0.0, 0.0,
            )
            post_only += int(result["bid_post_only"] == 1.0 and result["ask_post_only"] == 1.0)
            reduce_only += int(result["reduce_only"] == 1.0)
        except Exception:
            errors += 1
    elapsed = time.perf_counter() - started
    return {
        "receipt_version": RECEIPT_VERSION,
        "receipt_type": "local_quote_callback",
        "status": "PASS_LOCAL_NATIVE_QUOTE_BENCHMARK" if errors == 0 and post_only == iterations and reduce_only == 0 else "BLOCKED",
        "iterations": iterations,
        "errors": errors,
        "post_only_results": post_only,
        "reduce_only_results": reduce_only,
        "elapsed_seconds": elapsed,
        "iterations_per_second": iterations / elapsed if elapsed else None,
        "venue_connected": False,
        "orders_submitted": 0,
        "default_parameters_changed": False,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "Local Python-to-native quote callback only; no event-loop, venue latency, or production capacity evidence.",
    }


if __name__ == "__main__":
    output = run_benchmark()
    (ROOT / "evidence" / "LOCAL-QUOTE-BENCHMARK-latest.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
