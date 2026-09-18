from __future__ import annotations

import pytest

from scripts.paper_multisymbol_lifecycle import run_multisymbol_paper_lifecycle


def test_baseline_and_candidate_have_isolated_partial_fill_and_flatten_lifecycles():
    result = run_multisymbol_paper_lifecycle([
        {
            "instrument": "BTC",
            "baseline_bid": 99.50,
            "candidate_bid": 99.55,
            "trade_price": 99.54,
            "aggressor_side": "SELL",
            "entry_quantity": 1.0,
            "partial_fill_quantity": 0.4,
            "horizon_mid": 99.40,
            "tick_size": 0.01,
        },
        {
            "instrument": "ETH",
            "baseline_bid": 199.50,
            "candidate_bid": 199.55,
            "trade_price": 199.54,
            "aggressor_side": "SELL",
            "entry_quantity": 2.0,
            "partial_fill_quantity": 0.7,
            "horizon_mid": 199.80,
            "tick_size": 0.01,
        },
    ])
    assert result["status"] == "PAPER_LIFECYCLE_RESEARCH_ONLY"
    assert result["baseline"]["fills"] == 0
    assert result["candidate"]["fills"] == 2
    assert result["candidate"]["partial_fills"] == 2
    assert result["candidate"]["flattened_quantity"] == pytest.approx(1.1)
    assert result["candidate"]["open_quantity"] == pytest.approx(0.0)
    assert result["candidate"]["position_isolated"] is True
    assert result["candidate"]["realized_net"] != 0.0
    assert result["default_quote_impact"] is False


def test_multisymbol_paper_lifecycle_rejects_cross_symbol_or_invalid_quantity():
    with pytest.raises(ValueError, match="quantity"):
        run_multisymbol_paper_lifecycle([{
            "instrument": "BTC",
            "baseline_bid": 99.50,
            "candidate_bid": 99.55,
            "trade_price": 99.54,
            "aggressor_side": "SELL",
            "entry_quantity": 0.0,
            "partial_fill_quantity": 0.4,
            "horizon_mid": 99.40,
            "tick_size": 0.01,
        }])
