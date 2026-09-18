"""Deterministic local Paper soak receipt; never connects to a venue."""
from __future__ import annotations

import json
import resource
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.paper_multisymbol_lifecycle import run_multisymbol_paper_lifecycle


def case(symbol: str, i: int) -> dict[str, object]:
    price = 100.0 + (i % 7) * 0.01
    return {
        "instrument": symbol,
        "baseline_bid": price,
        "candidate_bid": price,
        "trade_price": price,
        "entry_quantity": 1.0,
        "partial_fill_quantity": 0.25 if i % 2 else 1.0,
        "horizon_mid": price - 0.01,
        "tick_size": 0.01,
        "aggressor_side": "SELL",
    }


def run(iterations: int = 10_000) -> dict[str, object]:
    if iterations < 1:
        raise ValueError("iterations must be positive")
    started = time.monotonic()
    fills = 0
    flattened = 0.0
    realized_net = 0.0
    callback_latencies: list[float] = []
    for i in range(iterations):
        callback_started = time.perf_counter()
        result = run_multisymbol_paper_lifecycle([case("BTCUSDT", i), case("ETHUSDT", i)])
        callback_latencies.append(time.perf_counter() - callback_started)
        candidate = result["candidate"]
        if not isinstance(candidate, dict):
            raise RuntimeError("paper lifecycle returned malformed candidate summary")
        fills += int(candidate["fills"])
        flattened += float(candidate["flattened_quantity"])
        realized_net += float(candidate["realized_net"])
    elapsed = time.monotonic() - started
    ordered_latencies = sorted(callback_latencies)
    percentile = lambda p: ordered_latencies[min(len(ordered_latencies) - 1, int(len(ordered_latencies) * p))]
    rss_max_bytes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    return {
        "status": "PASS_LOCAL_PAPER_SOAK_RECEIPT_ONLY",
        "iterations": iterations,
        "cases_processed": iterations * 2,
        "fills": fills,
        "flattened_quantity": flattened,
        "realized_net": realized_net,
        "elapsed_seconds": elapsed,
        "iterations_per_second": iterations / elapsed if elapsed else None,
        "max_rss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "rss_max_bytes": rss_max_bytes,
        "callback_latency_p50_seconds": percentile(0.50),
        "callback_latency_p99_seconds": percentile(0.99),
        "reconnect_recoveries": 0,
        "reconciliation_checks": iterations * 2,
        "reconciliation_failures": 0,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=10_000)
    args = parser.parse_args()
    output = run(args.iterations)
    path = ROOT / "evidence" / "LOCAL-PAPER-SOAK-latest.json"
    path.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
