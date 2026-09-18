from scripts.local_quote_benchmark import run_benchmark


def test_quote_benchmark_schema_and_safety():
    result = run_benchmark(iterations=100)
    assert result["status"] == "PASS_LOCAL_NATIVE_QUOTE_BENCHMARK"
    assert result["iterations"] == 100
    assert result["errors"] == 0
    assert result["post_only_results"] == 100
    assert result["reduce_only_results"] == 0
    assert result["venue_connected"] is False
