"""Offline tests against the actual native NT bindings, not book mocks."""
from decimal import Decimal
import sys
from pathlib import Path

import pytest
from nautilus_trader.model import (
    AggressorSide, BookOrder, BookType, CryptoPerpetual, Currency,
    InstrumentId, OrderBook, OrderSide, Price, Quantity, Symbol, TradeId, TradeTick,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


@pytest.fixture
def instrument():
    return CryptoPerpetual(
        InstrumentId.from_str('BTCUSDT-PERP.BINANCE'), Symbol.from_str('BTCUSDT'),
        Currency.from_str('BTC'), Currency.from_str('USDT'), Currency.from_str('USDT'),
        False, 2, 3, Price.from_str('0.01'), Quantity.from_str('0.001'), 0, 0,
    )


def test_parse_real_native_book(instrument):
    from bridge.nt_to_mmrs import parse_native_book
    book = OrderBook(instrument.id, BookType.L2_MBP)
    for side, px, qty, oid in [
        (OrderSide.BUY, '100.00', '0.003', 1),
        (OrderSide.BUY, '99.00', '0.004', 2),
        (OrderSide.SELL, '101.00', '0.005', 3),
    ]:
        book.add(BookOrder(side, Price.from_str(px), Quantity.from_str(qty), oid), 0, 0, 0)
    bids, asks = parse_native_book(book, 1)
    assert bids == [('100.00', '0.003')]
    assert asks == [('101.00', '0.005')]
    assert parse_native_book(OrderBook(instrument.id, BookType.L2_MBP), 1) == ([], [])
    with pytest.raises(ValueError):
        parse_native_book(book, 0)


@pytest.mark.parametrize('side,maker', [(AggressorSide.BUY, False), (AggressorSide.SELL, True)])
def test_trade_fields_native_enum_and_nanoseconds(instrument, side, maker):
    from bridge.nt_to_mmrs import trade_fields
    tick = TradeTick(instrument.id, Price.from_str('100.00'), Quantity.from_str('0.003'),
                     side, TradeId.from_str('trade-1'), 1_234_567_890, 1_234_567_891)
    assert trade_fields(tick) == ('100.00', '0.003', maker, 1234)


def test_unknown_aggressor_rejected(instrument):
    from bridge.nt_to_mmrs import trade_fields
    tick = TradeTick(instrument.id, Price.from_str('100.00'), Quantity.from_str('0.003'),
                     AggressorSide.NO_AGGRESSOR, TradeId.from_str('trade-2'), 0, 0)
    with pytest.raises(ValueError, match='aggressor'):
        trade_fields(tick)


def test_fill_fields_preserves_native_facts(instrument):
    from nautilus_trader.core import UUID4
    from nautilus_trader.model import (
        AccountId, ClientOrderId, LiquiditySide, Money, OrderFilled, OrderType,
        StrategyId, TraderId, VenueOrderId,
    )
    from bridge.nt_to_mmrs import fill_fields
    fill = OrderFilled(
        TraderId.from_str('TEST-001'), StrategyId.from_str('MM-001'), instrument.id,
        ClientOrderId.from_str('order-1'), VenueOrderId.from_str('venue-1'),
        AccountId.from_str('BINANCE-001'), TradeId.from_str('fill-1'),
        OrderSide.SELL, OrderType.LIMIT, Quantity.from_str('0.003'),
        Price.from_str('100.00'), Currency.from_str('USDT'), LiquiditySide.MAKER,
        UUID4(), 1_234_567_890, 1_234_567_891, False,
        commission=Money.from_str('-0.01 USDT'),
    )
    fields = fill_fields(fill)
    assert fields.instrument_id == fill.instrument_id
    assert fields.client_order_id == fill.client_order_id
    assert fields.trade_id == fill.trade_id
    assert fields.side == fill.order_side
    assert fields.price == fill.last_px
    assert fields.quantity == fill.last_qty
    assert fields.commission == fill.commission
    assert fields.liquidity_side == fill.liquidity_side
    assert fields.timestamp_ms == 1234


def test_native_price_uses_native_nearest_rounding(instrument):
    from bridge.mmrs_to_nt import native_price
    assert native_price(instrument, Decimal('100.006')) == instrument.make_price(Decimal('100.006'))
    assert str(native_price(instrument, Decimal('100.006'))) == '100.01'


def test_native_quantity_explicit_direction(instrument):
    from bridge.mmrs_to_nt import native_quantity
    assert str(native_quantity(instrument, Decimal('0.0019'), round_down=True)) == '0.001'
    assert str(native_quantity(instrument, Decimal('0.0019'), round_down=False)) == '0.002'
