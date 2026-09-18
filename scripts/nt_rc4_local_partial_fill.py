#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice deterministic local partial/full maker fill lifecycle."""
from __future__ import annotations

from pathlib import Path
import sys

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig, StrategyConfig
from nautilus_trader.model import (
    AccountType,
    AggressorSide,
    BookType,
    Currency,
    InstrumentId,
    Money,
    OmsType,
    OrderSide,
    Price,
    Quantity,
    TimeInForce,
    TradeId,
    TradeTick,
    TraderId,
)
from nautilus_trader.testkit.providers import TestInstrumentProvider
from nautilus_trader.trading import Strategy

NT_DOC_TUTORIALS = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/docs/tutorials"
sys.path.insert(0, str(NT_DOC_TUTORIALS))
from orderbook_data import deltas_from_frame  # noqa: E402


class FillConfig(StrategyConfig):
    _CUSTOM_FIELDS = ("instrument_id", "quantity_precision")

    def __new__(cls, *args: object, **kwargs: object):
        kwargs.pop("instrument_id", None)
        kwargs.pop("quantity_precision", None)
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, instrument_id: str, quantity_precision: int = 6, **_kwargs: object) -> None:
        super().__init__()
        self.instrument_id = instrument_id
        self.quantity_precision = quantity_precision


class LocalPartialFillStrategy(Strategy):
    def __init__(self, config: FillConfig) -> None:
        super().__init__(config)
        self._instrument_id = InstrumentId.from_str(config.instrument_id)
        self._active_order = None
        self.book_delta_count = 0
        self.submit_requests = 0
        self.submitted = 0
        self.accepted = 0
        self.partial_fills = 0
        self.final_fills = 0
        self.filled_quantity = 0.0
        self.rejected = 0
        self.post_only_seen = False
        self.reduce_only_seen = False
        self.maker_fills = 0
        self.total_commission = 0.0
        self.position_opened = False
        self.position_closed = False
        self.emergency_submit_requests = 0
        self.emergency_submitted = 0
        self.emergency_filled = 0
        self.emergency_reduce_only_seen = False
        self.emergency_active = False
        self.markout_bps: list[float] = []
        self.fill_price: float | None = None

    def _canonical_quantity(self) -> Quantity:
        precision = self.config.quantity_precision
        return Quantity.from_str(f"{0.002:.{precision}f}")

    def on_start(self) -> None:
        self.subscribe_book_deltas(self._instrument_id, BookType.L2_MBP, managed=True)
        self.subscribe_trades(self._instrument_id)

    def on_book_deltas(self, deltas) -> None:
        self.book_delta_count += 1
        if self._active_order is not None:
            return
        book = self.cache.order_book(deltas.instrument_id)
        if book is None:
            return
        bid = book.best_bid_price()
        if bid is None:
            return
        order = self.order_factory.limit(
            instrument_id=self._instrument_id,
            order_side=OrderSide.BUY,
            quantity=self._canonical_quantity(),
            price=bid,
            time_in_force=TimeInForce.GTC,
            post_only=True,
        )
        self._active_order = order
        self.post_only_seen = bool(order.is_post_only)
        self.reduce_only_seen = bool(order.is_reduce_only)
        self.submit_requests += 1
        self.submit_order(order)

    def on_order_submitted(self, event) -> None:
        if self.emergency_active:
            self.emergency_submitted += 1
        else:
            self.submitted += 1

    def on_order_accepted(self, event) -> None:
        self.accepted += 1

    def on_order_filled(self, event) -> None:
        if self.emergency_active:
            self.emergency_filled += 1
            return
        next_filled_quantity = self.filled_quantity + float(event.last_qty)
        self.filled_quantity = next_filled_quantity
        self.fill_price = float(event.last_px)
        self.total_commission += float(event.commission.as_decimal())
        if str(event.liquidity_side) == "MAKER":
            self.maker_fills += 1
        if next_filled_quantity < 0.002:
            self.partial_fills += 1
        else:
            self.final_fills += 1
            if not self.position_closed:
                flatten = self.order_factory.market(
                    instrument_id=self._instrument_id,
                    order_side=OrderSide.SELL,
                    quantity=self._canonical_quantity(),
                    reduce_only=True,
                )
                self.emergency_submit_requests += 1
                self.emergency_reduce_only_seen = bool(flatten.is_reduce_only)
                self.emergency_active = True
                self.submit_order(flatten)

    def on_position_opened(self, event) -> None:
        self.position_opened = True

    def on_position_closed(self, event) -> None:
        self.position_closed = True

    def on_trade(self, tick) -> None:
        if self.filled_quantity > 0 and self.fill_price is not None:
            markout = (float(tick.price) - self.fill_price) / self.fill_price * 10_000.0
            self.markout_bps.append(markout)

    def on_order_rejected(self, event) -> None:
        self.rejected += 1


def main() -> int:
    data_dir = Path(__file__).resolve().parents[1] / "vendor/nautilus-trader/test_data/binance"
    instrument = TestInstrumentProvider.btcusdt_binance()
    snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
    updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
    deltas = deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)
    first_bid = float(deltas[0].data[0].price) if hasattr(deltas[0], "data") else 20377.0
    last_ts = max(item.ts_event for item in deltas)
    trades = [
        TradeTick(
            instrument_id=instrument.id,
            price=Price(first_bid, precision=instrument.price_precision),
            size=Quantity(0.001, precision=instrument.size_precision),
            aggressor_side=AggressorSide.SELL,
            trade_id=TradeId("LATTICE-PARTIAL-1"),
            ts_event=last_ts + 1,
            ts_init=last_ts + 1,
        ),
        TradeTick(
            instrument_id=instrument.id,
            price=Price(first_bid, precision=instrument.price_precision),
            size=Quantity(0.001, precision=instrument.size_precision),
            aggressor_side=AggressorSide.SELL,
            trade_id=TradeId("LATTICE-FINAL-1"),
            ts_event=last_ts + 2,
            ts_init=last_ts + 2,
        ),
        TradeTick(
            instrument_id=instrument.id,
            price=Price(20370.0, precision=instrument.price_precision),
            size=Quantity(0.001, precision=instrument.size_precision),
            aggressor_side=AggressorSide.BUY,
            trade_id=TradeId("LATTICE-MARKOUT-1"),
            ts_event=last_ts + 3,
            ts_init=last_ts + 3,
        ),
    ]

    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-FILL-001")))
    engine.add_venue(
        venue=BINANCE_VENUE,
        oms_type=OmsType.NETTING,
        account_type=AccountType.CASH,
        base_currency=None,
        starting_balances=[Money(1_000_000, Currency.from_str("USDT"))],
        book_type=BookType.L2_MBP,
    )
    engine.add_instrument(instrument)
    engine.add_data(deltas + trades)
    strategy = LocalPartialFillStrategy(FillConfig(instrument_id=str(instrument.id)))
    engine.add_strategy(strategy)
    engine.run()

    result = {
        "phase": "L4 deterministic local partial/full fill lifecycle",
        "instrument": str(instrument.id),
        "book_deltas": strategy.book_delta_count,
        "submit_requests": strategy.submit_requests,
        "submitted": strategy.submitted,
        "accepted": strategy.accepted,
        "partial_fills": strategy.partial_fills,
        "final_fills": strategy.final_fills,
        "filled_quantity": strategy.filled_quantity,
        "maker_fills": strategy.maker_fills,
        "total_commission": strategy.total_commission,
        "position_opened": strategy.position_opened,
        "position_closed": strategy.position_closed,
        "emergency_submit_requests": strategy.emergency_submit_requests,
        "emergency_submitted": strategy.emergency_submitted,
        "emergency_filled": strategy.emergency_filled,
        "emergency_reduce_only_seen": strategy.emergency_reduce_only_seen,
        "markout_bps": strategy.markout_bps,
        "post_only_seen": strategy.post_only_seen,
        "reduce_only_seen": strategy.reduce_only_seen,
        "status": "PASS"
        if strategy.submit_requests == 1
        and strategy.submitted == 1
        and strategy.accepted == 1
        and strategy.partial_fills == 1
        and strategy.final_fills == 1
        and abs(strategy.filled_quantity - 0.002) < 1e-9
        and strategy.rejected == 0
        and strategy.maker_fills == 2
        and strategy.total_commission > 0.0
        and strategy.position_opened
        and strategy.position_closed
        and strategy.emergency_submit_requests == 1
        and strategy.emergency_submitted == 1
        and strategy.emergency_filled == 1
        and strategy.emergency_reduce_only_seen
        and len(strategy.markout_bps) >= 1
        and strategy.post_only_seen
        and not strategy.reduce_only_seen
        else "BLOCKED",
        "evidence_boundary": "Local NT rc4 BacktestEngine deterministic TradeTick-driven partial/full fill only; synthetic local fill fixture, not real venue maker-fill or profitability evidence.",
    }
    print(result)
    engine.dispose()
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
