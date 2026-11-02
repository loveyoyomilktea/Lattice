"""Run explicitly after frozen candidate NT wheel build; no remote calls."""
def test_native_funding_custom_page_export_is_loaded():
    from nautilus_trader.adapters import binance
    assert getattr(binance,'BinanceFuturesFundingIncomePage',None) is not None
    assert getattr(binance,'BinanceFuturesFundingIncomeRow',None) is not None
