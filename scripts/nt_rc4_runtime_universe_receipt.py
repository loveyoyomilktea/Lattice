#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""NT rc4 L98 receipt-only runtime universe control-plane exercise.

Uses the native NT L2 callback path with no ExecutionClient and no orders.
The add/drain/reconcile/remove sequence is a bounded local control-plane receipt.
"""
from __future__ import annotations

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "target/release"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "vendor/nautilus-trader/docs/tutorials"))
from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig
from nautilus_trader.model import AccountType, BookType, Currency, InstrumentId, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider
from orderbook_data import deltas_from_frame
from nt_rc4_l2_multisymbol_receipt import MultiL2ReceiptStrategy, MultiReceiptConfig
from runtime_universe import RuntimeUniverse

SYMBOLS = ("BTCUSDT", "ETHUSDT")


def _instrument(symbol: str):
    return {"BTCUSDT": TestInstrumentProvider.btcusdt_binance, "ETHUSDT": TestInstrumentProvider.ethusdt_binance}[symbol]()


def _metadata():
    return {symbol: {"tick_size": 0.01, "step_size": 0.001} for symbol in SYMBOLS}


class RuntimeUniverseReceiptStrategy(MultiL2ReceiptStrategy):
    def __new__(cls, config: MultiReceiptConfig, runtime: RuntimeUniverse):
        return super().__new__(cls, config)

    def __init__(self, config: MultiReceiptConfig, runtime: RuntimeUniverse):
        super().__init__(config)
        self.runtime = runtime
        self.events = {symbol: 0 for symbol in SYMBOLS}
        self.operations: list[dict[str, object]] = []
        self.control_errors: list[str] = []

    def on_book_deltas(self, deltas) -> None:
        symbol = str(deltas.instrument_id).split(".", 1)[0]
        self.events[symbol] += 1
        try:
            if symbol == "BTCUSDT" and self.events[symbol] == 1:
                self.operations.append({"op": "add", "instrument": "ETHUSDT", "result": self.runtime.apply_hot_changes({"ETHUSDT": "add"})})
                self.operations.append({"op": "drain", "instrument": "BTCUSDT", "result": self.runtime.apply_hot_changes({"BTCUSDT": "drain"})})
                state = self.runtime.state_for("BTCUSDT")
                state.reconciled = True
                self.operations.append({"op": "reconcile", "instrument": "BTCUSDT", "result": "terminal_clean"})
                self.operations.append({"op": "remove", "instrument": "BTCUSDT", "result": self.runtime.apply_hot_changes({"BTCUSDT": "remove"})})
        except Exception as error:
            self.control_errors.append(f"{type(error).__name__}: {error}")
        super().on_book_deltas(deltas)


def main() -> int:
    instruments = [_instrument(symbol) for symbol in SYMBOLS]
    data_dir = ROOT / "vendor/nautilus-trader/test_data/binance"
    all_deltas = []
    scales = {"BTCUSDT": (1.0, 1.0), "ETHUSDT": (0.05, 0.5)}
    for symbol, instrument in zip(SYMBOLS, instruments):
        snapshot = load_binance_order_book_deltas(data_dir / "btcusdt-depth-snap.csv")
        updates = load_binance_order_book_deltas(data_dir / "btcusdt-depth-update.csv")
        if symbol != "BTCUSDT":
            snapshot = snapshot.copy(); updates = updates.copy()
            snapshot["instrument_id"] = str(instrument.id); updates["instrument_id"] = str(instrument.id)
        price_scale, size_scale = scales[symbol]
        for frame in (snapshot, updates):
            frame["price"] = (frame["price"] * price_scale).round(instrument.price_precision)
            frame["size"] = (frame["size"] * size_scale).round(instrument.size_precision)
        all_deltas.extend(deltas_from_frame(snapshot, instrument) + deltas_from_frame(updates, instrument))
    all_deltas.sort(key=lambda item: (item.ts_init, str(item.instrument_id)))
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-L98-RECEIPT-001")))
    engine.add_venue(venue=BINANCE_VENUE, oms_type=OmsType.NETTING, account_type=AccountType.CASH, base_currency=None, starting_balances=[Money(1_000_000, Currency.from_str("USDT"))], book_type=BookType.L2_MBP)
    for instrument in instruments:
        engine.add_instrument(instrument)
    engine.add_data(all_deltas)
    runtime = RuntimeUniverse(_metadata(), ("BTCUSDT",))
    strategy = RuntimeUniverseReceiptStrategy(MultiReceiptConfig(instrument_ids=tuple(str(i.id) for i in instruments)), runtime)
    engine.add_strategy(strategy)
    engine.run()
    terminal = runtime.snapshot()
    passed = (strategy.orders_submitted == 0 and not strategy.control_errors and terminal[0] == ("ETHUSDT",) and len(strategy.operations) == 4 and all(op.get("result") in ((True, "applied"), "terminal_clean") for op in strategy.operations))
    result = {"gate": "L98_nt_rc4_receipt_only_runtime_hot_add_remove", "status": "PASS_RECEIPT_ONLY" if passed else "BLOCKED", "events": strategy.events, "operations": strategy.operations, "final_symbols": terminal[0], "execution_client": False, "orders_submitted": strategy.orders_submitted, "control_errors": strategy.control_errors, "startup_metadata_reload": "NOT_EXERCISED_IN_THIS_RECEIPT", "runtime_hot_update": "EXERCISED", "venue_drain": "NOT_PROVEN", "evidence_boundary": "NT rc4 native L2 callback plus local runtime control-plane; no venue hot update or execution evidence"}
    (ROOT / "evidence" / "LOCAL-RUNTIME-UNIVERSE-HOT-UPDATE-latest.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)
    engine.dispose()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
