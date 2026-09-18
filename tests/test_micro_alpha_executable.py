from __future__ import annotations

import pytest

from scripts.micro_alpha_executable import compare_executable_shadow_quotes


def test_executable_shadow_candidate_changes_center_preserves_passivity():
    result = compare_executable_shadow_quotes(
        bid=99.0, ask=101.0, tick_size=0.01,
        baseline_reservation=100.0, candidate_reservation=100.05,
        half_spread=0.5,
    )
    assert result["status"] == "RESEARCH_ONLY"
    assert result["default_quote_impact"] is False
    assert result["baseline"]["bid_price"] == pytest.approx(99.5)
    assert result["candidate"]["bid_price"] == pytest.approx(99.55)
    assert result["candidate"]["ask_price"] == pytest.approx(100.55)
    assert result["baseline"]["bid_price"] < result["baseline"]["ask_price"]
    assert result["candidate"]["bid_post_only"] == 1.0
    assert result["candidate"]["ask_post_only"] == 1.0
    assert result["candidate"]["reduce_only"] == 0.0


def test_executable_shadow_candidate_fails_closed_on_crossing_or_invalid_input():
    with pytest.raises(ValueError, match="finite"):
        compare_executable_shadow_quotes(
            bid=float("nan"), ask=101.0, tick_size=0.01,
            baseline_reservation=100.0, candidate_reservation=100.05,
            half_spread=0.5,
        )
    with pytest.raises(ValueError, match="passive"):
        compare_executable_shadow_quotes(
            bid=99.0, ask=101.0, tick_size=0.01,
            baseline_reservation=100.0, candidate_reservation=102.0,
            half_spread=0.5,
        )
