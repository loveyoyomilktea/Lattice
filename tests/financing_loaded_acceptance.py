"""Explicit loaded financing acceptance, run after the frozen NT build."""
def test_financing_export_exists():
    from nautilus_trader.adapters import binance
    assert callable(getattr(binance, 'load_binance_financing_facts', None))
