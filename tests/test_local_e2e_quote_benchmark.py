from scripts.local_e2e_quote_benchmark import run_benchmark


def test_e2e_quote_benchmark_reports_multisymbol_latency():
    result = run_benchmark(symbols=3, iterations=100)
    assert result["status"] == "PASS_LOCAL_E2E_QUOTE_BENCHMARK"
    assert result["symbols"] == 3
    assert result["calls"] == 300
    assert result["errors"] == 0
    assert result["post_only_results"] == 300
    assert result["p99_seconds"] >= result["p50_seconds"]
    assert result["venue_connected"] is False
