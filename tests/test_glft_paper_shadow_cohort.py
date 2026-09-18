from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.glft_paper_shadow_cohort import run_glft_cohort, write_glft_receipt


@pytest.fixture
def sample_case():
    return {
        "instrument": "BTCUSDT",
        "horizon_ms": 1000,
        "volatility_regime": "low",
        "inventory_regime": "long",
        "direction": "BUY",
        "reconnect_mode": "none",
        "entry_mid": 100.0,
        "as_reservation": 100.0,
        "half_spread": 0.5,
        "trade_price": 99.49,
        "horizon_mid": 99.0,
        "quantity": 1.0,
        "inventory": 1.0,
        "funding": -0.01,
        "maker_fee_rate": 0.0002,
        "flatten_fee_rate": 0.0004,
        "max_inventory": 10.0,
        "max_notional": 10_000.0,
    }


def test_identifiable_paired_variants_share_inputs_and_emit_layered_metrics(sample_case):
    result = run_glft_cohort([sample_case])
    assert result["status"] == "PAPER_SHADOW_RESEARCH_ONLY"
    assert result["default_quote_impact"] is False
    assert result["candidate_mode"] == "SHADOW_ONLY"
    assert result["stratification_fields"] == [
        "instrument", "horizon_ms", "volatility_regime", "inventory_regime", "direction", "reconnect_mode"
    ]
    group = result["groups"][0]
    assert group["paired_cases"] == 1
    for variant in ("as_only", "as_stationary_glft"):
        metrics = group[variant]
        assert {"maker_entry", "adverse_selection", "entry_deviation", "flatten_deviation", "fees", "funding", "realized_net"} <= metrics.keys()
        assert metrics["fees"]["maker"] >= 0
        assert metrics["fees"]["flatten"] >= 0
    assert group["as_only"]["maker_entry"]["fills"] == 1
    assert group["as_stationary_glft"]["maker_entry"]["fills"] == 0
    assert group["as_only"]["realized_net"] < 0


def test_strata_are_not_merged_and_invalid_risk_is_rejected(sample_case):
    second = dict(sample_case, instrument="ETHUSDT", reconnect_mode="reconnect", direction="SELL")
    result = run_glft_cohort([sample_case, second])
    assert len(result["groups"]) == 2
    assert {g["strata"]["instrument"] for g in result["groups"]} == {"BTCUSDT", "ETHUSDT"}
    with pytest.raises(ValueError, match="risk limit"):
        run_glft_cohort([dict(sample_case, quantity=11.0)])


def test_receipt_is_deterministic_and_local(tmp_path, sample_case):
    result = run_glft_cohort([sample_case])
    path = write_glft_receipt(result, tmp_path / "glft-cohort.json")
    loaded = json.loads(path.read_text())
    assert loaded == result
    assert loaded["network_access"] is False
    assert loaded["evidence_boundary"].startswith("local deterministic")
