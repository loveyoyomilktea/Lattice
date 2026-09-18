from __future__ import annotations

import pytest

from scripts.micro_alpha_signals import signal_catalog, validate_shadow_observation


def test_signal_catalog_declares_current_state_and_research_boundaries():
    catalog = signal_catalog()
    assert catalog["microprice"]["status"] == "WIRED"
    assert catalog["obi"]["status"] == "WIRED"
    assert catalog["ofi"]["status"] in {"IMPLEMENTED", "WIRED"}
    assert catalog["volatility"]["role"] == "spread"
    assert catalog["inventory"]["role"] in {"reservation", "risk"}
    assert catalog["queue_proxy"]["status"] == "SHADOW_ONLY"
    assert catalog["queue_proxy"]["predicts_future_direction"] is False


def test_shadow_observation_requires_finite_current_state_and_future_label():
    observation = validate_shadow_observation(
        signal_name="obi",
        signal_value=0.25,
        event_sequence=7,
        event_ts_ns=1_000,
        horizon_ms=5_000,
        entry_mid=100.0,
        horizon_mid=99.5,
    )
    assert observation["signal_name"] == "obi"
    assert observation["horizon_ms"] == 5_000
    assert observation["directional_markout_bps"] == pytest.approx(-50.0)

    with pytest.raises(ValueError, match="finite"):
        validate_shadow_observation(
            signal_name="obi", signal_value=float("nan"), event_sequence=7,
            event_ts_ns=1_000, horizon_ms=5_000, entry_mid=100.0, horizon_mid=99.5,
        )
    with pytest.raises(ValueError, match="positive"):
        validate_shadow_observation(
            signal_name="obi", signal_value=0.25, event_sequence=7,
            event_ts_ns=1_000, horizon_ms=5_000, entry_mid=0.0, horizon_mid=99.5,
        )
