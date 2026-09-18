from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.signal_state_store import SignalStateStore


def run_receipt() -> dict[str, object]:
    store = SignalStateStore(("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE"))
    updates = (
        ("BTCUSDT-PERP.BINANCE", 1, 0.50, 0.20, 0.010),
        ("ETHUSDT-PERP.BINANCE", 1, -0.50, -0.20, 0.030),
        ("ETHUSDT-PERP.BINANCE", 2, -0.25, -0.10, 0.020),
        ("BTCUSDT-PERP.BINANCE", 2, 0.75, 0.30, 0.015),
    )
    for instrument, sequence, ofi, queue, volatility in updates:
        store.update(instrument, sequence, ofi=ofi, queue_pressure=queue, realized_volatility=volatility)
    states = {
        instrument: store.get(instrument).__dict__
        for instrument in ("BTCUSDT-PERP.BINANCE", "ETHUSDT-PERP.BINANCE")
    }
    isolated = (
        states["BTCUSDT-PERP.BINANCE"]["ofi"] == 0.75
        and states["ETHUSDT-PERP.BINANCE"]["ofi"] == -0.25
        and states["BTCUSDT-PERP.BINANCE"]["sequence"] == 2
        and states["ETHUSDT-PERP.BINANCE"]["sequence"] == 2
    )
    return {
        "phase": "L60_multisymbol_signal_state_isolation_receipt",
        "status": "PASS_LOCAL_NATIVE" if isolated and store.all_ready() else "BLOCKED",
        "states": states,
        "interleaved_updates": len(updates),
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local per-instrument signal state store and deterministic interleaving only; no execution or venue evidence.",
    }


if __name__ == "__main__":
    print(json.dumps(run_receipt(), sort_keys=True))
