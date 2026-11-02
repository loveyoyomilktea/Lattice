from pathlib import Path


def test_vpin_policy_owns_numeric_actions_not_bridge_mapping():
    text = Path('vendor/market-maker-rs/src/analytics/vpin.rs').read_text()
    assert 'pub vpin_scale: Decimal' in text
    assert 'pub half_spread_multiplier: Decimal' in text
