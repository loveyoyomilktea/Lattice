"""Rebuild gate: execute against the native wheel, never a Python book mirror."""
import pytest
from decimal import Decimal

from nautilus_trader.common import Cache
from nautilus_trader.model import InstrumentId


def test_missing_book_snapshot_is_none_on_original_cache_owner():
    cache = Cache()
    assert not cache.has_order_book(InstrumentId.from_str('BTCUSDT-PERP.BINANCE'))
    assert cache.order_book_snapshot(InstrumentId.from_str('BTCUSDT-PERP.BINANCE')) is None


@pytest.fixture
def populated_native_cache():
    from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
    from nautilus_trader.model import (
        AccountType, BookAction, BookOrder, BookType, CryptoPerpetual, Currency,
        Money, OmsType, OrderBookDelta, OrderBookDeltas, OrderSide, Price, Quantity,
        Symbol, Venue, MarkPriceUpdate,
    )
    from nautilus_trader.trading import Strategy

    engine = BacktestEngine(BacktestEngineConfig(bypass_logging=True))
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    engine.add_venue(Venue('BINANCE'), OmsType.NETTING, AccountType.MARGIN,
                     [Money.from_str('10000 USDT')])
    instrument = CryptoPerpetual(
        iid, Symbol('BTCUSDT'), Currency.from_str('BTC'), Currency.from_str('USDT'),
        Currency.from_str('USDT'), False, 2, 3, Price.from_str('0.01'),
        Quantity.from_str('0.001'), 0, 0,
    )
    engine.add_instrument(instrument)

    class Subscriber(Strategy):
        def on_start(self):
            self.subscribe_book_deltas(iid, BookType.L2_MBP, managed=True)

    subscriber = Subscriber()
    engine.add_strategy(subscriber)
    deltas = []
    for side, sign in ((OrderSide.BUY, -1), (OrderSide.SELL, 1)):
        for index in range(1, 121):
            deltas.append(OrderBookDelta(
                iid, BookAction.ADD,
                BookOrder(side, Price.from_str(f'{1000 + sign * index}.00'),
                          Quantity.from_str(f'{index}.123'), len(deltas) + 1),
                128 if len(deltas) == 239 else 0, len(deltas) + 1, 100, 100,
            ))
    engine.add_data([OrderBookDeltas(iid, deltas)])
    engine.run()
    try:
        yield engine.cache, subscriber.cache, iid
    finally:
        engine.dispose()


def test_fixture_has_original_native_l2_book(populated_native_cache):
    cache, actor_cache, iid = populated_native_cache
    assert cache.shares_owner(actor_cache)
    book = cache.order_book(iid)
    assert len(book.bids()) == len(book.asks()) == 120
    assert book.update_count == 240


@pytest.mark.parametrize('depth', [0, 1, 17, 100, 200])
def test_bounded_projection_matches_original_native_book(populated_native_cache, depth):
    cache, actor_cache, iid = populated_native_cache
    original = cache.order_book(iid)  # Full clone only in this correctness oracle.
    snapshot = cache.order_book_snapshot(iid, depth=depth)
    assert type(snapshot) is dict
    assert set(snapshot) == {'bids', 'asks', 'best_bid', 'best_ask', 'update_count', 'ts_last', 'midpoint'}
    assert [(p, Decimal(q)) for p, q in snapshot['bids']] == [(str(level.price), Decimal(str(level.size())))
                                for level in original.bids()[:depth]]
    assert [(p, Decimal(q)) for p, q in snapshot['asks']] == [(str(level.price), Decimal(str(level.size())))
                                for level in original.asks()[:depth]]
    assert snapshot['best_bid'] == str(original.best_bid_price()) == '999.00'
    assert snapshot['best_ask'] == str(original.best_ask_price()) == '1001.00'
    assert Decimal(snapshot['midpoint']) == (Decimal(str(original.best_bid_price())) + Decimal(str(original.best_ask_price()))) / 2
    assert snapshot['update_count'] == original.update_count == 240
    assert snapshot['ts_last'] == original.ts_last == 100
    assert cache.shares_owner(actor_cache)
    assert actor_cache.order_book_snapshot(iid, depth) == snapshot
    # Mutating the detached primitive result cannot mutate the native owner.
    snapshot['bids'].clear()
    assert len(cache.order_book_snapshot(iid, depth)['bids']) == min(depth, 120)


def test_default_depth_is_100(populated_native_cache):
    cache, _, iid = populated_native_cache
    assert cache.order_book_snapshot(iid) == cache.order_book_snapshot(iid, 100)
    assert len(cache.order_book_snapshot(iid)['bids']) == 100


def test_negative_depth_is_rejected(populated_native_cache):
    cache, _, iid = populated_native_cache
    with pytest.raises((OverflowError, ValueError)):
        cache.order_book_snapshot(iid, -1)


def test_projection_depth_above_bound_is_rejected(populated_native_cache):
    cache, _, iid = populated_native_cache
    with pytest.raises(ValueError):
        cache.order_book_snapshot(iid, 1001)
