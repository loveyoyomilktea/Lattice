"""Local bounded-queue callback/backpressure benchmark; no network."""
from __future__ import annotations

import json
import queue
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECEIPT_VERSION = 1
sys.path.insert(0, str(ROOT / "target" / "release"))
import lattice_py


def run_stress(symbols: int = 10, events_per_symbol: int = 10_000, queue_size: int = 128) -> dict[str, object]:
    if symbols < 1 or events_per_symbol < 1 or queue_size < 1:
        raise ValueError("symbols, events_per_symbol, and queue_size must be positive")
    work: queue.Queue[tuple[int, int]] = queue.Queue(maxsize=queue_size)
    submitted = processed = dropped = max_depth = 0
    started = time.perf_counter()
    for sequence in range(1, events_per_symbol + 1):
        for symbol in range(symbols):
            work.put((symbol, sequence))
            submitted += 1
            max_depth = max(max_depth, work.qsize())
        while not work.empty():
            symbol, seq = work.get_nowait()
            try:
                lattice_py.compute_quote_plan_with_signals(
                    f"SIM{symbol}-PERP.BINANCE", 100.0, 100.2, 10.0, 12.0, 100.1, 0.1,
                    seq, 0.0, 100.1, 1.0, 0.1, 1.0, 0.01, 1.0,
                    0.0002, 0.01, 0.01, 0.0, 0.0, 0.0, 0.0,
                )
                processed += 1
            except Exception:
                dropped += 1
            finally:
                work.task_done()
    elapsed = time.perf_counter() - started
    return {
        "receipt_version": RECEIPT_VERSION,
        "receipt_type": "local_event_loop_backpressure",
        "status": "PASS_LOCAL_BACKPRESSURE_RECEIPT_ONLY" if submitted == processed and dropped == 0 else "BLOCKED",
        "symbols": symbols,
        "events_per_symbol": events_per_symbol,
        "queue_size": queue_size,
        "submitted_events": submitted,
        "processed_events": processed,
        "dropped_events": dropped,
        "max_queue_depth": max_depth,
        "elapsed_seconds": elapsed,
        "events_per_second": processed / elapsed if elapsed else None,
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "event_loop_model": "bounded_fifo_single_consumer",
        "evidence_boundary": "Local bounded FIFO callback processing only; no venue latency or production capacity evidence.",
    }


if __name__ == "__main__":
    output = run_stress()
    (ROOT / "evidence" / "LOCAL-BACKPRESSURE-BENCHMARK-latest.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
