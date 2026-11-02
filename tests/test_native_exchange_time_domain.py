"""Native clock domain contract; no venue calls and no inferred wall/mono conversion."""
import os
import pytest


def test_native_time_domain_accessor_uses_same_process_epoch():
    from nautilus_trader.adapters import binance
    sample = getattr(binance, 'exchange_time_domain_now', None)
    if not callable(sample):
        if os.environ.get('LATTICE_REQUIRE_TIME_DOMAIN') == '1':
            pytest.fail('NOT_LOADED native exchange_time_domain_now')
        pytest.skip('NOT_LOADED native time-domain accessor; B1 required')
    epoch, first = sample()
    again, second = sample()
    assert type(epoch) is str and epoch and epoch == again
    assert type(first) is int and type(second) is int and 0 <= first <= second
