from scripts.local_backpressure_benchmark import run_stress


def test_backpressure_stress_has_no_drops():
    result = run_stress(symbols=3, events_per_symbol=100, queue_size=8)
    assert result["status"] == "PASS_LOCAL_BACKPRESSURE_RECEIPT_ONLY"
    assert result["submitted_events"] == 300
    assert result["processed_events"] == 300
    assert result["dropped_events"] == 0
    assert result["max_queue_depth"] <= 8
    assert result["venue_connected"] is False
