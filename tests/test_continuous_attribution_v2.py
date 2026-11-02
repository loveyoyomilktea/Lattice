from test_maker_sizing_binding import load_module


def test_sim_v2_snapshot_distinguishes_unavailable_samples():
    attribution = load_module().NettingAttribution()
    snapshot = attribution.snapshot()
    assert snapshot['fill_updates'] == 0
    sim = snapshot['native_sim']
    assert sim['source'] == 'SIM'
    assert list(sim['markout_sample_counts']) == [0, 0, 0, 0]
    assert list(sim['markout_values']) == [None, None, None, None]
    assert list(sim['markout_unavailable_counts']) == [0, 0, 0, 0]
