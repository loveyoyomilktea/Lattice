from scripts.micro_alpha_shadow import FutureMidShadowTracker


def test_signal_and_quote_timestamps_are_independent_domains():
    tracker = FutureMidShadowTracker(("BTC",), horizons_ms=(1_000,))
    tracker.observe_signal(
        "BTC", signal_name="obi", signal_value=0.1, side="BUY",
        sequence=1, event_ts_ns=10_000_000, entry_mid=100.0,
    )
    tracker.on_quote("BTC", sequence=1, event_ts_ns=5_000_000_000, mid=100.1)
    tracker.observe_signal(
        "BTC", signal_name="obi", signal_value=0.2, side="BUY",
        sequence=2, event_ts_ns=20_000_000, entry_mid=100.0,
    )
    assert tracker.pending_count("BTC") == 1
