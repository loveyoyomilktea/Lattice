#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Deterministic multi-instrument local partial-fill/flatten lifecycle."""
from __future__ import annotations
import importlib.util
from pathlib import Path
from decimal import Decimal
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("local_partial", ROOT / "scripts/nt_rc4_local_partial_fill.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig
from nautilus_trader.model import AccountType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.model import BookType, OrderSide, Price, Quantity, TimeInForce
from nautilus_trader.testkit.providers import TestInstrumentProvider
sys.path.insert(0, str(ROOT / "target/release"))
import lattice_py


PRICE_PRECISION = {"BTCUSDT.BINANCE": 2, "ETHUSDT.BINANCE": 2}


def _format_decimal(value: float, precision: int) -> str:
    if precision < 0 or not Decimal(str(value)).is_finite():
        raise ValueError("invalid precision input")
    return f"{Decimal(str(value)):.{precision}f}"


def format_price_for_instrument(value: float, price_precision: int) -> str:
    return _format_decimal(value, price_precision)


def format_quantity_for_instrument(value: float, quantity_precision: int) -> str:
    return _format_decimal(value, quantity_precision)


def build_data(symbol, instrument, scale):
    directory = ROOT / "vendor/nautilus-trader/test_data/binance"
    snap = load_binance_order_book_deltas(directory / "btcusdt-depth-snap.csv").copy()
    updates = load_binance_order_book_deltas(directory / "btcusdt-depth-update.csv").copy()
    for frame in (snap, updates):
        frame["instrument_id"] = str(instrument.id)
        frame["price"] = (frame["price"] * scale).round(instrument.price_precision)
        frame["size"] = (frame["size"] * 0.5).round(instrument.size_precision)
    snap.loc[pd.Timestamp("2022-11-01 23:49:39.146001+00:00")] = {
        "instrument_id": str(instrument.id), "action": "ADD", "side": "SELL",
        "price": round(20477.0 * scale, instrument.price_precision), "size": 1.0,
        "order_id": 0, "flags": 32, "sequence": int(snap.iloc[0]["sequence"]),
    }
    deltas = mod.deltas_from_frame(snap, instrument) + mod.deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)
    first_bid = 20377.0 * scale
    first_ask = 20477.0 * scale
    quote = lattice_py.compute_signal_quote_plan(
        str(instrument.id), [(first_bid, 1.77 * scale * 0 + 0.885, first_ask, 1.0)],
        1, int(deltas[0].ts_event), [(first_bid + first_ask) / 2.0][0:1], int(deltas[0].ts_event), 0,
        None, None, None, None, None, None, 0.0, (first_bid + first_ask) / 2.0,
        1.0, 1.0, 0.1, 1.0, 0.0002, 0.0002, 0.01, 0.001, 0.0, 0.0, 0.0, 0.0,
    )
    fill_price = quote["bid_price"]
    last_ts = max(item.ts_event for item in deltas)
    trades = [
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(fill_price, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.SELL, trade_id=mod.TradeId(f"L56-{symbol}-PARTIAL"), ts_event=last_ts+1, ts_init=last_ts+1),
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(fill_price, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.SELL, trade_id=mod.TradeId(f"L56-{symbol}-FINAL"), ts_event=last_ts+2, ts_init=last_ts+2),
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(fill_price*1.001, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.BUY, trade_id=mod.TradeId(f"L56-{symbol}-MARKOUT"), ts_event=last_ts+3, ts_init=last_ts+3),
    ]
    return deltas + trades


def main():
    btc = TestInstrumentProvider.btcusdt_binance()
    eth = TestInstrumentProvider.ethusdt_binance()
    instruments = [btc, eth]
    data = build_data("BTC", btc, 1.0) + build_data("ETH", eth, 0.5)
    data.sort(key=lambda item: (item.ts_init, str(item.instrument_id)))
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-L23-MULTI")))
    engine.add_venue(venue=BINANCE_VENUE, oms_type=OmsType.NETTING, account_type=AccountType.CASH, base_currency=None, starting_balances=[Money(1_000_000, Currency.from_str("USDT"))], book_type=mod.BookType.L2_MBP)
    for instrument in instruments:
        engine.add_instrument(instrument)
    engine.add_data(data)
    class UnifiedStrategy(mod.LocalPartialFillStrategy):
        def on_book_deltas(self, deltas):
            self.book_delta_count += 1
            if self._active_order is not None:
                return
            book = self.cache.order_book(deltas.instrument_id)
            if book is None or book.best_bid_price() is None or book.best_ask_price() is None:
                return
            bid, ask = float(book.best_bid_price()), float(book.best_ask_price())
            bids, asks = tuple(book.bids()), tuple(book.asks())
            plan = lattice_py.compute_signal_quote_plan(
                str(self._instrument_id), [(bid, float(bids[0].size()), ask, float(asks[0].size()))],
                self.book_delta_count, int(deltas.ts_event), [(bid + ask) / 2.0], int(deltas.ts_event), 0,
                None, None, None, None, None, None, 0.0, (bid + ask) / 2.0, 1.0,
                1.0, 0.1, 1.0, 0.0002, 0.0002, 0.01, 0.001, 0.0, 0.0, 0.0, 0.0,
            )
            order = self.order_factory.limit(instrument_id=self._instrument_id, order_side=OrderSide.BUY,
                quantity=Quantity.from_str(format_quantity_for_instrument(0.002, self.config.quantity_precision)), price=Price.from_str(format_price_for_instrument(plan["bid_price"], PRICE_PRECISION[str(self._instrument_id)])),
                time_in_force=TimeInForce.GTC, post_only=True)
            self._active_order = order
            self.post_only_seen = bool(order.is_post_only)
            self.reduce_only_seen = bool(order.is_reduce_only)
            self.submit_requests += 1
            self.submit_order(order)
    strategies = [UnifiedStrategy(mod.FillConfig(instrument_id=str(instrument.id), quantity_precision=instrument.size_precision)) for instrument in instruments]
    for strategy in strategies:
        engine.add_strategy(strategy)
    engine.run()
    states = {}
    for instrument, strategy in zip(instruments, strategies):
        states[str(instrument.id)] = {"price_precision": instrument.price_precision, "quantity_precision": instrument.size_precision, "book_deltas": strategy.book_delta_count, "submit_requests": strategy.submit_requests, "accepted": strategy.accepted, "partial_fills": strategy.partial_fills, "final_fills": strategy.final_fills, "filled_quantity": strategy.filled_quantity, "emergency_submitted": strategy.emergency_submitted, "emergency_filled": strategy.emergency_filled, "position_opened": strategy.position_opened, "position_closed": strategy.position_closed, "maker_fills": strategy.maker_fills, "emergency_reduce_only_seen": strategy.emergency_reduce_only_seen, "errors": strategy.rejected}
    passed = all(v["book_deltas"] > 0 and v["submit_requests"] == 1 and v["accepted"] == 1 and v["partial_fills"] == 1 and v["final_fills"] == 1 and abs(v["filled_quantity"]-0.002) < 1e-9 and v["emergency_submitted"] == 1 and v["emergency_filled"] == 1 and v["position_opened"] and v["position_closed"] and v["maker_fills"] == 2 and v["emergency_reduce_only_seen"] and v["errors"] == 0 for v in states.values())
    print({"phase":"L56 quote-consistent multi-instrument unified partial/full lifecycle", "symbols":list(states), "states":states, "execution":"local_backtest_only", "orders_submitted_to_venue":0, "status":"PASS" if passed else "BLOCKED", "evidence_boundary":"Two independent NT Strategy instances using unified Rust/PyO3 quote planning with synthetic fill prices derived from the same quote plan; local fixture only, not venue evidence."})
    engine.dispose()
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
