from decimal import Decimal

import lattice_py
import pytest


def ready_quote(**kwargs):
    model = lattice_py.NettingModel('LAYERS', **kwargs)
    for now, mid in ((1000, '100'), (2000, '100.01'), (3000, '99.99')):
        model.observe_price(mid, now)
        result = model.quote(mid, '0', [('99', '1')], [('101', '1')], now)
    assert result['status'] == 'READY'
    return result


def assert_linear_layers(result, count):
    bids, asks = result['bid_levels'], result['ask_levels']
    assert len(bids) == len(asks) == count
    assert all(isinstance(value, str) for value in bids + asks)
    r = Decimal(result['r'])
    bid_width = Decimal(result['delta_bid_abs'])
    ask_width = Decimal(result['delta_ask_abs'])
    assert r > 0 and bid_width > 0 and ask_width > 0
    for level, (bid, ask) in enumerate(zip(bids, asks), 1):
        assert Decimal(bid) == r - level * bid_width
        assert Decimal(ask) == r + level * ask_width
        assert 0 < Decimal(bid) < Decimal(ask)


@pytest.mark.parametrize('bad', ['NaN', 'sNaN', 'Infinity', '-Infinity', '0', '-1'])
def test_rejects_invalid_decimal_inputs(bad):
    model = lattice_py.NettingModel('LAYERS')
    with pytest.raises(ValueError):
        model.quote(bad, '0', [('99', '1')], [('101', '1')], 1000)


@pytest.mark.parametrize('bad', [1.0, Decimal('1'), None])
def test_rejects_non_string_decimal_inputs(bad):
    model = lattice_py.NettingModel('LAYERS')
    with pytest.raises(TypeError):
        model.quote(bad, '0', [('99', '1')], [('101', '1')], 1000)


@pytest.mark.parametrize('bad, error', [
    (0, ValueError), (-1, OverflowError), (21, ValueError),
    (1.5, TypeError), (Decimal('3'), TypeError), ('3', TypeError),
    (None, TypeError), (False, ValueError),
])
def test_requires_positive_integer_level_count(bad, error):
    with pytest.raises(error) as exc:
        lattice_py.NettingModel('LAYERS', num_levels=bad)
    assert 'unexpected keyword' not in str(exc.value)


def test_boolean_true_follows_native_integer_conversion():
    assert_linear_layers(ready_quote(num_levels=True), 1)


def test_explicit_levels_keep_linear_distances_without_mid_clamping():
    assert_linear_layers(ready_quote(num_levels=4), 4)


def test_linear_raw_prices_default_three_levels():
    assert_linear_layers(ready_quote(), 3)
