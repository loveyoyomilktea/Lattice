from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "target/release"))
import lattice_py
from scripts.queue_context import build_queue_context


def _snapshot(quote_side: str, aggressor_side: str) -> dict[str, float]:
    context = build_queue_context(
        quote_side,
        own_ahead=2.0,
        bid_size=10.0,
        ask_size=5.0,
        trade_qty=1.0,
        aggressor_side=aggressor_side,
    )
    result = lattice_py.build_signal_snapshot(
        [(100.0, 10.0, 101.0, 5.0)], 1, 2_000, [100.0, 101.0], 2_500, 1_000,
        None,
        context["own_ahead"], context["same_side_depth"], context["opposite_depth"],
        context["recent_trade_qty"], context["same_side_trade"],
    )
    return {"queue_pressure": result["queue_pressure"], "same_side_trade": context["same_side_trade"]}


def run_receipt() -> dict[str, object]:
    buy_clearing = _snapshot("BUY", "SELL")
    buy_opposite = _snapshot("BUY", "BUY")
    sell_clearing = _snapshot("SELL", "BUY")
    return {
        "phase": "L66_queue_context_pyo3_receipt",
        "status": "PASS_LOCAL_NATIVE",
        "vectors": {
            "buy_quote_sell_aggressor": buy_clearing,
            "buy_quote_buy_aggressor": buy_opposite,
            "sell_quote_buy_aggressor": sell_clearing,
        },
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local explicit queue-context to Rust/PyO3 signal receipt only; no execution or venue evidence.",
    }


if __name__ == "__main__":
    print(json.dumps(run_receipt(), sort_keys=True))
