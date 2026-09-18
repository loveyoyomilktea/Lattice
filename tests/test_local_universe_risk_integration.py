from scripts.local_universe_risk_integration import run_receipt


def test_universe_risk_integration_distinguishes_reload_hot_update_and_venue_drain():
    result = run_receipt()
    assert result["status"] == "PASS_LOCAL_UNIVERSE_RISK_INTEGRATION"
    assert result["startup_metadata_reload"]["result"] == (True, "refreshed")
    assert result["risk"]["hedged_allowed"] == ("allowed", 2.0, 0.0)
    assert result["risk"]["gross_blocked"][0] == "grossnotionalexceeded"
    assert result["reconciliation"]["blocked"] == (False, "orders_remain")
    assert result["runtime_hot_update"]["drain"] == (True, "applied")
    assert result["runtime_hot_update"]["remove"] == (True, "applied")
    assert result["runtime_hot_update"]["final_symbols"] == ["ETHUSDT"]
    assert result["venue_drain"]["status"] == "NOT_PROVEN"
