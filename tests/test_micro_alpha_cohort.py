from __future__ import annotations

import pytest

from scripts.micro_alpha_cohort import FrozenShadowCohort


def test_frozen_cohort_pairs_baseline_and_candidate_on_same_future_mid():
    cohort = FrozenShadowCohort(("BTC",), horizons_ms=(1_000,))
    cohort.observe(
        "BTC", sequence=1, event_ts_ns=1_000_000_000, entry_mid=100.0,
        baseline_value=0.1, candidate_value=0.2, baseline_side="BUY", candidate_side="BUY",
        baseline_reservation=100.01, candidate_reservation=100.02,
    )
    results = cohort.on_quote("BTC", sequence=2, event_ts_ns=2_000_000_000, mid=99.5)
    assert len(results) == 2
    assert {item["variant"] for item in results} == {"baseline", "candidate"}
    assert all(item["directional_markout_bps"] == pytest.approx(-50.0) for item in results)
    summary = cohort.summary()
    assert summary["paired_observations"] == 1
    assert summary["by_variant"]["baseline"]["count"] == 1
    assert summary["by_variant"]["candidate"]["count"] == 1
    cohort.on_quote("BTC", sequence=100, event_ts_ns=3_000_000_000, mid=100.0)
    cohort.observe(
        "BTC", sequence=2, event_ts_ns=3_000_000_000, entry_mid=100.0,
        baseline_value=0.1, candidate_value=0.2, baseline_side="BUY", candidate_side="BUY",
        baseline_reservation=100.01, candidate_reservation=100.02,
    )
    assert summary["promotion_status"] == "RESEARCH_ONLY"


def test_frozen_cohort_rejects_mismatched_or_invalid_inputs():
    cohort = FrozenShadowCohort(("BTC",), horizons_ms=(1_000,))
    with pytest.raises(ValueError, match="same side"):
        cohort.observe(
            "BTC", sequence=1, event_ts_ns=1, entry_mid=100.0,
            baseline_value=0.1, candidate_value=0.2, baseline_side="BUY", candidate_side="SELL",
        )
    with pytest.raises(ValueError, match="finite"):
        cohort.observe(
            "BTC", sequence=1, event_ts_ns=1, entry_mid=100.0,
            baseline_value=float("nan"), candidate_value=0.2, baseline_side="BUY", candidate_side="BUY",
        )
