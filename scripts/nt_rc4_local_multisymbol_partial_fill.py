#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Deterministic multi-instrument local partial-fill/flatten lifecycle."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("local_partial", ROOT / "scripts/nt_rc4_local_partial_fill.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig
from nautilus_trader.model import AccountType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider


def build_data(symbol, instrument, scale):
    directory = ROOT / "vendor/nautilus-trader/test_data/binance"
    snap = load_binance_order_book_deltas(directory / "btcusdt-depth-snap.csv").copy()
    updates = load_binance_order_book_deltas(directory / "btcusdt-depth-update.csv").copy()
    for frame in (snap, updates):
        frame["instrument_id"] = str(instrument.id)
        frame["price"] = (frame["price"] * scale).round(instrument.price_precision)
        frame["size"] = (frame["size"] * 0.5).round(instrument.size_precision)
    deltas = mod.deltas_from_frame(snap, instrument) + mod.deltas_from_frame(updates, instrument)
    deltas.sort(key=lambda item: item.ts_init)
    first_bid = float(deltas[0].data[0].price) if hasattr(deltas[0], "data") else 20377.0 * scale
    last_ts = max(item.ts_event for item in deltas)
    trades = [
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(first_bid, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.SELL, trade_id=mod.TradeId(f"L23-{symbol}-PARTIAL"), ts_event=last_ts+1, ts_init=last_ts+1),
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(first_bid, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.SELL, trade_id=mod.TradeId(f"L23-{symbol}-FINAL"), ts_event=last_ts+2, ts_init=last_ts+2),
        mod.TradeTick(instrument_id=instrument.id, price=mod.Price(first_bid*1.001, precision=instrument.price_precision), size=mod.Quantity(0.001, precision=instrument.size_precision), aggressor_side=mod.AggressorSide.BUY, trade_id=mod.TradeId(f"L23-{symbol}-MARKOUT"), ts_event=last_ts+3, ts_init=last_ts+3),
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
    strategies = [mod.LocalPartialFillStrategy(mod.FillConfig(instrument_id=str(instrument.id), quantity_precision=instrument.size_precision)) for instrument in instruments]
    for strategy in strategies:
        engine.add_strategy(strategy)
    engine.run()
    states = {}
    for instrument, strategy in zip(instruments, strategies):
        states[str(instrument.id)] = {"book_deltas": strategy.book_delta_count, "submit_requests": strategy.submit_requests, "accepted": strategy.accepted, "partial_fills": strategy.partial_fills, "final_fills": strategy.final_fills, "filled_quantity": strategy.filled_quantity, "emergency_submitted": strategy.emergency_submitted, "emergency_filled": strategy.emergency_filled, "position_opened": strategy.position_opened, "position_closed": strategy.position_closed, "maker_fills": strategy.maker_fills, "emergency_reduce_only_seen": strategy.emergency_reduce_only_seen, "errors": strategy.rejected}
    passed = all(v["book_deltas"] > 0 and v["submit_requests"] == 1 and v["accepted"] == 1 and v["partial_fills"] == 1 and v["final_fills"] == 1 and abs(v["filled_quantity"]-0.002) < 1e-9 and v["emergency_submitted"] == 1 and v["emergency_filled"] == 1 and v["position_opened"] and v["position_closed"] and v["maker_fills"] == 2 and v["emergency_reduce_only_seen"] and v["errors"] == 0 for v in states.values())
    print({"phase":"L23 deterministic multi-instrument local partial/full lifecycle", "symbols":list(states), "states":states, "execution":"local_backtest_only", "orders_submitted_to_venue":0, "status":"PASS" if passed else "BLOCKED", "evidence_boundary":"Two independent NT Strategy instances in one deterministic BacktestEngine; synthetic local fixture, not venue evidence."})
    engine.dispose()
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(main())
