from __future__ import annotations

import pytest

from scripts.paper_executable_cohort import run_paper_cohort, run_stratified_paper_cohort


def test_paper_cohort_applies_explicit_maker_fill_model_and_separates_costs():
    result = run_paper_cohort([
        {
            "instrument": "BTC",
            "entry_mid": 100.0,
            "baseline_reservation": 100.0,
            "candidate_reservation": 100.05,
            "half_spread": 0.5,
            "bid": 99.0,
            "ask": 101.0,
            "trade_price": 99.54,
            "aggressor_side": "SELL",
            "horizon_mid": 99.40,
            "quantity": 1.0,
            "tick_size": 0.01,
        }
    ])
    assert result["status"] == "PAPER_RESEARCH_ONLY"
    assert result["baseline"]["cases"] == 1
    assert result["candidate"]["cases"] == 1
    assert result["candidate"]["maker_fee"] > 0.0
    assert result["candidate"]["flatten_fee"] > 0.0
    assert result["candidate"]["mean_adverse_selection_bps"] > 0.0
    assert result["candidate"]["realized_net"] < 0.0
    assert result["default_quote_impact"] is False




def test_stratified_cohort_freezes_dimensions_and_keeps_incomplete_groups_research_only():
    base = {
        "instrument": "BTC", "entry_mid": 100.0,
        "baseline_reservation": 100.0, "candidate_reservation": 100.0,
        "half_spread": 0.5, "bid": 99.0, "ask": 101.0,
        "trade_price": 99.54, "horizon_mid": 99.40, "quantity": 1.0, "tick_size": 0.01,
        "horizon_ms": 1000, "volatility_regime": "low", "inventory_regime": "flat",
        "direction": "BUY", "reconnect_mode": "none", "aggressor_side": "SELL",
    }
    result = run_stratified_paper_cohort([base, dict(base, horizon_ms=5000, volatility_regime="high")])
    assert result["status"] == "PAPER_STRATIFIED_RESEARCH_ONLY"
    assert result["promotion_status"] == "RESEARCH_ONLY"
    assert result["default_quote_impact"] is False
    assert len(result["groups"]) == 2
    assert all("maker_fee" in group["candidate"] and "flatten_fee" in group["candidate"] for group in result["groups"])

    with pytest.raises(ValueError, match="paper case fields"):
        run_paper_cohort([{
            "instrument": "BTC", "entry_mid": 100.0,
            "baseline_reservation": 100.0, "candidate_reservation": 100.0,
            "half_spread": 0.5, "bid": 99.0, "ask": 101.0,
            "trade_price": 99.5, "horizon_mid": 99.0,
            "quantity": 1.0, "tick_size": 0.01,
        }])
