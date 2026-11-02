"""Loaded original model: independent event streams, never fabricated time."""
import pytest
import lattice_py


def quote(model, timestamp):
    return model.quote('100', '0', [('99', '10')], [('101', '10')], timestamp)


def test_trade_event_can_precede_latest_quote_decision():
    model = lattice_py.NettingModel('BTCUSDT-PERP.BINANCE')
    quote(model, 2000)
    model.trade('100', '1', False, 1990)
    quote(model, 2001)
    model.trade('100', '1', True, 1991)


def test_each_stream_rejects_only_its_own_backward_time():
    model = lattice_py.NettingModel('BTCUSDT-PERP.BINANCE')
    model.trade('100', '1', False, 3000)
    quote(model, 2000)
    with pytest.raises(ValueError, match='backward trade timestamp'):
        model.trade('100', '1', False, 2999)
    with pytest.raises(ValueError, match='backward quote timestamp'):
        quote(model, 1999)
