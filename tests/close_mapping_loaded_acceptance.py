"""Explicit new-NT-wheel offline acceptance; never sends an order."""
import pytest
from nautilus_trader.model import (InstrumentId, StrategyId, TraderId, ClientOrderId,
    PositionId, OrderSide, Quantity, Price, LimitOrder)
from nautilus_trader.core import UUID4

@pytest.mark.parametrize('leg,side', [('LONG',OrderSide.SELL),('SHORT',OrderSide.BUY)])
def test_loaded_close_mapping_uses_live_shared_builder(leg,side):
    from nautilus_trader import _libnautilus
    probe = getattr(_libnautilus.binance, '_probe_binance_futures_close_mapping', None)
    assert callable(probe), 'new shared native close probe not loaded'
    order=LimitOrder(trader_id=TraderId('T-001'),strategy_id=StrategyId('S-001'),
        instrument_id=InstrumentId.from_str('BTCUSDT-PERP.BINANCE'),client_order_id=ClientOrderId('close-test'),
        order_side=side,quantity=Quantity.from_str('0.001'),price=Price.from_str('100.0'),
        init_id=UUID4(),ts_init=1,post_only=True,reduce_only=True,
        time_in_force=__import__('nautilus_trader.model',fromlist=['TimeInForce']).TimeInForce.GTC,quote_quantity=False)
    result=probe(order,PositionId(f'BTCUSDT-PERP.BINANCE-{leg}'))
    assert result['wire']['positionSide']==leg
    assert result['wire']['timeInForce']=='GTX'
    assert 'reduceOnly' not in result['wire']
    with pytest.raises(ValueError):
        probe(order,PositionId('custom-position'))
