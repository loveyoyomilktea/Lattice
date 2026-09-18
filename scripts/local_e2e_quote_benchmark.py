"""Local multi-instrument Python->PyO3 quote callback benchmark."""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECEIPT_VERSION = 1
sys.path.insert(0, str(ROOT / "target" / "release"))
import lattice_py


def run_benchmark(symbols: int = 10, iterations: int = 10_000) -> dict[str, object]:
    if symbols < 1 or iterations < 1:
        raise ValueError("symbols and iterations must be positive")
    latencies: list[float] = []
    errors = 0
    post_only = 0
    for sequence in range(1, iterations + 1):
        for symbol_index in range(symbols):
            started = time.perf_counter()
            try:
                result = lattice_py.compute_quote_plan_with_signals(
                    f"SIM{symbol_index}-PERP.BINANCE", 100.0, 100.2, 10.0, 12.0, 100.1, 0.1,
                    sequence, 0.0, 100.1, 1.0, 0.1, 1.0, 0.01, 1.0,
                    0.0002, 0.01, 0.01, 0.0, 0.0, 0.0, 0.0,
                )
                post_only += int(result["bid_post_only"] == 1.0 and result["ask_post_only"] == 1.0)
            except Exception:
                errors += 1
            latencies.append(time.perf_counter() - started)
    ordered = sorted(latencies)
    def percentile(p: float) -> float:
        return ordered[min(len(ordered) - 1, int(len(ordered) * p))]
    calls = symbols * iterations
    return {
        "receipt_version": RECEIPT_VERSION,
        "receipt_type": "local_multi_instrument_quote_callback",
        "status": "PASS_LOCAL_E2E_QUOTE_BENCHMARK" if errors == 0 and post_only == calls else "BLOCKED",
        "symbols": symbols,
        "iterations": iterations,
        "calls": calls,
        "errors": errors,
        "post_only_results": post_only,
        "p50_seconds": percentile(0.50),
        "p95_seconds": percentile(0.95),
        "p99_seconds": percentile(0.99),
        "mean_seconds": statistics.fmean(latencies),
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "Local multi-instrument Python-to-native callback timing only; not venue latency or production capacity.",
    }


if __name__ == "__main__":
    output = run_benchmark()
    (ROOT / "evidence" / "LOCAL-E2E-QUOTE-BENCHMARK-latest.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
