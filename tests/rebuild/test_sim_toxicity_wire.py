import lattice_py


def test_sim_toxicity_unavailable_without_actual_resolved_fill_history():
    owner = lattice_py.NettingAttribution()
    signal = owner.toxicity_signal('SPYUSDT-PERP.BINANCE', 1_000_000_000)
    assert signal['owner'] == 'SIM'
    assert signal['circuit_level'] is None
