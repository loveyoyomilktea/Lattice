from test_maker_sizing_binding import load_module


def test_sim_resolution_timer_wire_is_loaded():
    attribution = load_module().NettingAttribution()
    # Required capability: never substitute a quote for an absent horizon sample,
    # skip this test, or probe the removed vendor/legacy bridge exports.
    assert callable(getattr(attribution, 'resolve_markouts', None)), (
        'NettingAttribution must expose the native horizon-resolution passthrough'
    )
    attribution.on_quote('BTC', 99.0, 101.0, 0)
    attribution.on_fill('BTC', 'T-1', '99', '1', 'BUY', None, None, 0,
                        'MAKER_ENTRY', liquidity_side='MAKER')
    attribution.resolve_markouts('BTC', 1_000_000_000, None)
    snapshot = attribution.snapshot()['native_sim']
    assert list(snapshot['markout_unavailable_counts']) == [1, 0, 0, 0]
    assert list(snapshot['markout_sample_counts']) == [0, 0, 0, 0]
    assert list(snapshot['markout_values']) == [None, None, None, None]
