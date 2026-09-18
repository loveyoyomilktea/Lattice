from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "target/release"))
import lattice_py


def _quote(*weights: float, levels=None, previous_levels=None, queue=None, prices=None) -> dict[str, float]:
    levels = levels or [(100.0, 5.0, 101.0, 3.0)]
    previous_levels = previous_levels or [(100.0, 2.0, 101.0, 4.0)]
    queue = queue or (2.0, 10.0, 5.0, 1.0, True)
    prices = prices or [100.0, 101.0]
    return lattice_py.compute_signal_quote_plan(
        "BTCUSDT.BINANCE",
        levels,
        7,
        2_000,
        prices,
        2_500,
        1_000,
        previous_levels,
        *queue,
        0.0,
        100.6,
        1.0,
        0.1,
        1.0,
        0.2,
        1.0,
        0.0002,
        0.01,
        0.001,
        *weights,
    )


def compare_signal_overlay_vectors() -> dict[str, object]:
    cases = (
        {
            "name": "positive_flow",
            "levels": [(100.0, 8.0, 101.0, 3.0)],
            "previous_levels": [(100.0, 5.0, 101.0, 6.0)],
            "queue": (2.0, 10.0, 5.0, 1.0, True),
            "prices": [100.0, 101.0],
            "weights": (0.0, 0.001, 0.001, 0.0),
        },
        {
            "name": "negative_flow",
            "levels": [(100.0, 3.0, 101.0, 8.0)],
            "previous_levels": [(100.0, 6.0, 101.0, 5.0)],
            "queue": (8.0, 10.0, 5.0, 1.0, False),
            "prices": [100.0, 101.0],
            "weights": (0.0, 0.001, 0.001, 0.0),
        },
        {
            "name": "volatility_spread",
            "levels": [(100.0, 5.0, 101.0, 3.0)],
            "previous_levels": [(100.0, 2.0, 101.0, 4.0)],
            "queue": (2.0, 10.0, 5.0, 1.0, True),
            "prices": [100.0, 102.0, 100.0],
            "weights": (0.0, 0.0, 0.0, 1.0),
        },
    )
    vectors = []
    for case in cases:
        baseline = _quote(0.0, 0.0, 0.0, 0.0, levels=case["levels"], previous_levels=case["previous_levels"], queue=case["queue"], prices=case["prices"])
        overlay = _quote(*case["weights"], levels=case["levels"], previous_levels=case["previous_levels"], queue=case["queue"], prices=case["prices"])
        vectors.append({
            "name": case["name"],
            "signal_ofi": overlay["signal_ofi"],
            "signal_queue_pressure": overlay["signal_queue_pressure"],
            "reservation_delta": overlay["reservation_price"] - baseline["reservation_price"],
            "spread_delta": overlay["spread"] - baseline["spread"],
            "maker_semantics_preserved": (
                overlay["bid_post_only"] == 1.0
                and overlay["ask_post_only"] == 1.0
                and overlay["reduce_only"] == 0.0
            ),
        })
    return {
        "status": "RESEARCH_RECEIPT",
        "vector_count": len(vectors),
        "vectors": vectors,
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local deterministic multi-vector PyO3 signal-overlay comparison only; no execution or venue evidence.",
    }


def compare_queue_weight_quote() -> dict[str, object]:
    default = _quote(0.0, 0.0, 0.0, 0.0)
    zero_weight = _quote(0.0, 0.0, 0.0, 0.0)
    enabled = _quote(0.0, 0.0, 0.001, 0.0)
    return {
        "status": "RESEARCH_RECEIPT",
        "default": default,
        "zero_weight": zero_weight,
        "enabled": enabled,
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local deterministic queue-weight comparison only; no execution or venue evidence.",
    }


def compare_queue_direction_quotes() -> dict[str, object]:
    positive = _quote(0.0, 0.0, 0.001, 0.0, queue=(2.0, 10.0, 5.0, 1.0, True))
    negative = _quote(0.0, 0.0, 0.001, 0.0, queue=(10.0, 10.0, 5.0, 1.0, False))
    baseline_positive = _quote(0.0, 0.0, 0.0, 0.0, queue=(2.0, 10.0, 5.0, 1.0, True))
    baseline_negative = _quote(0.0, 0.0, 0.0, 0.0, queue=(10.0, 10.0, 5.0, 1.0, False))
    return {
        "status": "RESEARCH_RECEIPT",
        "positive": {
            "queue_pressure": positive["signal_queue_pressure"],
            "reservation_delta": positive["reservation_price"] - baseline_positive["reservation_price"],
        },
        "negative": {
            "queue_pressure": negative["signal_queue_pressure"],
            "reservation_delta": negative["reservation_price"] - baseline_negative["reservation_price"],
        },
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local deterministic queue-direction overlay comparison only; no execution or venue evidence.",
    }


def compare_signal_overlay_quotes() -> dict[str, object]:
    baseline = _quote(0.0, 0.0, 0.0, 0.0)
    overlay = _quote(0.0, 0.001, 0.001, 0.0)
    return {
        "status": "RESEARCH_RECEIPT",
        "baseline": baseline,
        "overlay": overlay,
        "orders_submitted": 0,
        "execution_client": False,
        "evidence_boundary": "Local deterministic PyO3 signal-overlay comparison only; no execution or venue evidence.",
    }


if __name__ == "__main__":
    import json
    print(json.dumps(compare_signal_overlay_vectors(), sort_keys=True))
