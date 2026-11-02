import lattice_py


def test_model_emits_raw_signals_and_target_from_one_account_inventory():
    model = lattice_py.NettingModel('SPYUSDT-PERP.BINANCE')
    result = model.quote('100', '2', [('99', '2')], [('101', '1')], 1000,
                         capital_allocation='1000', mark_price='100')
    assert 'z_obi' in result and 'z_ofi' in result
    assert 'q_eff' in result and 'target_inventory' in result
    assert result['q_current'] == '2'
