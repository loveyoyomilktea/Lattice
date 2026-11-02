"""Pending custom funding artifact; run explicitly after candidate installation."""
import pytest


def page_wire():
    return dict(instrument_id='BTCUSDT-PERP.BINANCE',request_id='request-original',product_type='USD_M',
        configured_environment='LIVE',ts_request=100,ts_received=110,start=1_000_000_000,end=2_000_000_000,
        query_start_ms=1000,query_end_ms=2000,limit=2,page=1,completeness='UNPROVEN',ts_event=110,ts_init=110,
        rows=[dict(symbol='BTCUSDT',income_type='FUNDING_FEE',income='-0.00123000',asset='USDT',time=1001,
            info=None,tran_id=42,trade_id=None)])


@pytest.mark.parametrize('field,value',[('configured_environment','Live'),('product_type','USDT_FUTURES'),
    ('query_start_ms',999),('ts_received',99),('page',2),('limit',0)])
def test_custom_page_deserialization_enforces_same_native_contract(field,value):
    from nautilus_trader.adapters import binance
    cls=getattr(binance,'BinanceFuturesFundingIncomePage',None)
    assert cls is not None,'new native artifact required; cannot validate through substitute'
    row=page_wire();row[field]=value
    with pytest.raises(ValueError):cls.from_dict(row)


def test_custom_page_preserves_exact_income_and_duplicate_rows():
    from nautilus_trader.adapters import binance
    cls=getattr(binance,'BinanceFuturesFundingIncomePage',None)
    assert cls is not None,'new native artifact required'
    row=page_wire();row['rows']*=2
    page=cls.from_dict(row)
    assert page.to_dict()['rows']==row['rows']
    assert page.completeness=='UNPROVEN'
