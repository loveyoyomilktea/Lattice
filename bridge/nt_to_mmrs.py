"""Extract native facts only; no portfolio queries, pricing policy or state."""
from typing import NamedTuple

from nautilus_trader.model import (
    AggressorSide, ClientOrderId, InstrumentId, LiquiditySide, Money, OrderBook,
    OrderFilled, OrderSide, Price, Quantity, TradeId, TradeTick,
)


class FillFields(NamedTuple):
    """Unmodified execution facts; commission retains its native currency/sign."""

    instrument_id: InstrumentId
    client_order_id: ClientOrderId
    trade_id: TradeId
    side: OrderSide
    price: Price
    quantity: Quantity
    commission: Money | None
    liquidity_side: LiquiditySide
    timestamp_ms: int


def fill_fields(fill: OrderFilled) -> FillFields:
    return FillFields(
        fill.instrument_id, fill.client_order_id, fill.trade_id, fill.order_side,
        fill.last_px, fill.last_qty, fill.commission, fill.liquidity_side,
        fill.ts_event // 1_000_000,
    )


def parse_native_book(
    book: OrderBook, depth: int,
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Read native aggregated levels in their existing price priority order."""
    if depth <= 0:
        raise ValueError('depth must be positive')
    from bridge.native_book_projection import NativeBookProjection
    if isinstance(book, NativeBookProjection):
        return ([(str(p), str(q)) for p, q in book.snapshot['bids'][:depth]],
                [(str(p), str(q)) for p, q in book.snapshot['asks'][:depth]])
    return (
        [(str(level.price), str(level.size())) for level in book.bids(depth)],
        [(str(level.price), str(level.size())) for level in book.asks(depth)],
    )


def trade_fields(tick: TradeTick) -> tuple[str, str, bool, int]:
    """Return price, quantity, buyer-maker flag, and event milliseconds."""
    if tick.aggressor_side == AggressorSide.BUY:
        buyer_maker = False
    elif tick.aggressor_side == AggressorSide.SELL:
        buyer_maker = True
    else:
        raise ValueError('unknown trade aggressor side')
    return str(tick.price), str(tick.size), buyer_maker, tick.ts_event // 1_000_000
