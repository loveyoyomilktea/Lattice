from scripts.micro_alpha_cohort import FrozenShadowCohort


def test_signal_and_quote_timestamps_are_independent_domains():
    cohort = FrozenShadowCohort(("BTC",), horizons_ms=(1_000,))
    cohort.observe(
        "BTC", sequence=1, event_ts_ns=10_000_000, entry_mid=100.0,
        baseline_value=0.1, candidate_value=0.2,
        baseline_side="BUY", candidate_side="BUY",
    )
    cohort.on_quote("BTC", sequence=1, event_ts_ns=5_000_000_000, mid=100.1)
    cohort.observe(
        "BTC", sequence=2, event_ts_ns=20_000_000, entry_mid=100.0,
        baseline_value=0.1, candidate_value=0.2,
        baseline_side="BUY", candidate_side="BUY",
    )
    assert cohort.pending_count() == 1
