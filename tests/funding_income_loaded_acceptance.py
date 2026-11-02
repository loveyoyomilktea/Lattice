"""Loaded funding export acceptance; no credentials, requests, or fallback.

Run explicitly when installing the frozen NT wheel. Until then this is expected
RED, not part of the ordinary test discovery and not runtime funding evidence.
"""

def test_loaded_funding_income_export_available():
    from nautilus_trader.adapters import binance
    assert callable(getattr(binance, 'load_binance_funding_income', None)), (
        'approved funding wire is not in the loaded canonical NT wheel')
