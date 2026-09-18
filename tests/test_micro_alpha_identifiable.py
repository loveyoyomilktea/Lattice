from __future__ import annotations

import pytest

from scripts.micro_alpha_identifiable import compare_shadow_quote_variants


def test_candidate_changes_only_reservation_center_and_preserves_maker_contract():
    result = compare_shadow_quote_variants(
        mid=100.0,
        bid=99.0,
        ask=101.0,
        obi=0.4,
        ofi=0.2,
        candidate_weight=0.25,
        tick_size=0.01,
    )
    assert result["status"] == "RESEARCH_ONLY"
    assert result["default_quote_impact"] is False
    assert result["baseline"]["bid_price"] == result["candidate"]["bid_price"]
    assert result["baseline"]["ask_price"] == result["candidate"]["ask_price"]
    assert result["candidate"]["reservation_price"] != result["baseline"]["reservation_price"]
    assert result["candidate"]["bid_post_only"] == 1.0
    assert result["candidate"]["ask_post_only"] == 1.0
    assert result["candidate"]["reduce_only"] == 0.0


def test_identifiable_shadow_quote_rejects_invalid_inputs():
    with pytest.raises(ValueError, match="finite"):
        compare_shadow_quote_variants(
            mid=float("nan"), bid=99.0, ask=101.0, obi=0.1, ofi=0.1,
            candidate_weight=0.25, tick_size=0.01,
        )
    with pytest.raises(ValueError, match="positive"):
        compare_shadow_quote_variants(
            mid=100.0, bid=99.0, ask=101.0, obi=0.1, ofi=0.1,
            candidate_weight=0.25, tick_size=0.0,
        )
