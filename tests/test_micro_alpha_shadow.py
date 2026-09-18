from __future__ import annotations

import pytest

from scripts.micro_alpha_shadow import FutureMidShadowTracker


def test_future_mid_shadow_resolves_per_instrument_and_horizon():
    tracker = FutureMidShadowTracker(("BTC", "ETH"), horizons_ms=(1_000, 5_000))
    tracker.observe_signal(
        "BTC", signal_name="obi", signal_value=0.2, side="BUY",
        sequence=1, event_ts_ns=1_000_000_000, entry_mid=100.0,
    )
    assert tracker.pending_count() == 1
    assert tracker.pending_count("BTC") == 1
    assert tracker.pending_count("ETH") == 0
    assert tracker.on_quote("ETH", sequence=1, event_ts_ns=2_000_000_000, mid=200.0) == []
    resolved = tracker.on_quote("BTC", sequence=2, event_ts_ns=2_000_000_000, mid=99.5)
    assert len(resolved) == 1
    assert resolved[0]["instrument"] == "BTC"
    assert resolved[0]["horizon_ms"] == 1_000
    assert resolved[0]["directional_markout_bps"] == pytest.approx(-50.0)
    assert tracker.pending_count() == 1
    assert tracker.pending_count("BTC") == 1
    assert tracker.pending_count("ETH") == 0


def test_future_mid_shadow_rejects_invalid_or_out_of_order_events():
    tracker = FutureMidShadowTracker(("BTC",), horizons_ms=(1_000,))
    with pytest.raises(ValueError, match="unknown instrument"):
        tracker.observe_signal(
            "ETH", signal_name="obi", signal_value=0.1, side="BUY",
            sequence=1, event_ts_ns=1, entry_mid=100.0,
        )
    with pytest.raises(ValueError, match="finite"):
        tracker.observe_signal(
            "BTC", signal_name="obi", signal_value=float("nan"), side="BUY",
            sequence=1, event_ts_ns=1, entry_mid=100.0,
        )
    tracker.observe_signal(
        "BTC", signal_name="obi", signal_value=0.1, side="SELL",
        sequence=1, event_ts_ns=1_000, entry_mid=100.0,
    )
    tracker.on_quote("BTC", sequence=1, event_ts_ns=2_000, mid=100.0)
    tracker.observe_signal(
        "BTC", signal_name="obi", signal_value=0.1, side="BUY",
        sequence=2, event_ts_ns=2_000, entry_mid=100.0,
    )
