import pytest

from scripts.micro_alpha_executable import compare_executable_shadow_quotes
from scripts.micro_alpha_identifiable import compare_shadow_quote_variants
from scripts.micro_alpha_signals import validate_shadow_observation


def test_research_numeric_boundaries_reject_boolean_values():
    with pytest.raises(ValueError):
        validate_shadow_observation(
            signal_name="obi", signal_value=True, event_sequence=1,
            event_ts_ns=1, horizon_ms=1000, entry_mid=100.0, horizon_mid=100.0,
        )
    with pytest.raises(ValueError):
        compare_shadow_quote_variants(
            mid=100.0, bid=99.0, ask=101.0, obi=False, ofi=0.0,
            candidate_weight=0.1, tick_size=0.01,
        )
    with pytest.raises(ValueError):
        compare_executable_shadow_quotes(
            bid=99.0, ask=101.0, tick_size=0.01,
            baseline_reservation=100.0, candidate_reservation=True, half_spread=0.5,
        )
