#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""L99 NT rc4 native L2 receipt for metadata refresh and reconciliation failure injection."""
from __future__ import annotations
from pathlib import Path
import sys
import json
from urllib.request import Request
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "target/release"), str(Path(__file__).resolve().parent), str(ROOT / "vendor/nautilus-trader/docs/tutorials")]
from nautilus_trader.adapters.binance import BINANCE_VENUE, load_binance_order_book_deltas
from nautilus_trader.backtest import BacktestEngine
from nautilus_trader.config import BacktestEngineConfig
from nautilus_trader.model import AccountType, BookType, Currency, Money, OmsType, TraderId
from nautilus_trader.testkit.providers import TestInstrumentProvider
from orderbook_data import deltas_from_frame
from nt_rc4_l2_multisymbol_receipt import MultiL2ReceiptStrategy, MultiReceiptConfig
from runtime_universe import RuntimeUniverse
from scripts.binance_rest_safety import safe_urlopen


def row(symbol, tick="0.01", step="0.001"):
    return {"symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3, "filters": [{"filterType": "PRICE_FILTER", "tickSize": tick}, {"filterType": "LOT_SIZE", "stepSize": step, "minQty": step}]}

def live_exchange_info():
    request = Request("https://testnet.binancefuture.com/fapi/v1/exchangeInfo", headers={"User-Agent": "Project-Lattice-readonly-probe/1.0"})
    with safe_urlopen(request, timeout=15) as response:
        return json.load(response)

class L99Strategy(MultiL2ReceiptStrategy):
    def __new__(cls, config, runtime, metadata):
        return super().__new__(cls, config)
    def __init__(self, config, runtime, metadata):
        super().__init__(config); self.runtime = runtime; self.metadata = metadata; self.events = 0; self.receipts = []
    def on_book_deltas(self, deltas):
        self.events += 1
        if self.events == 1:
            self.receipts.append({"operation": "metadata_refresh", "result": self.runtime.refresh_metadata(self.metadata)})
            self.receipts.append({"operation": "reconcile_failure_injection", "result": self.runtime.reconcile("BTCUSDT", owned_open_orders=1, nonzero_positions=0)})
            self.receipts.append({"operation": "drain", "result": self.runtime.apply_hot_changes({"BTCUSDT": "drain"})})
            self.receipts.append({"operation": "reconcile_terminal_clean", "result": self.runtime.reconcile("BTCUSDT", owned_open_orders=0, nonzero_positions=0)})
            self.receipts.append({"operation": "remove", "result": self.runtime.apply_hot_changes({"BTCUSDT": "remove"})})
        super().on_book_deltas(deltas)

def main():
    instruments = [TestInstrumentProvider.btcusdt_binance(), TestInstrumentProvider.ethusdt_binance()]
    data_dir = ROOT / "vendor/nautilus-trader/test_data/binance"
    data = []
    for symbol, instrument, scale in [("BTCUSDT", instruments[0], (1.0, 1.0)), ("ETHUSDT", instruments[1], (0.05, 0.5))]:
        frames = [load_binance_order_book_deltas(data_dir / name) for name in ("btcusdt-depth-snap.csv", "btcusdt-depth-update.csv")]
        for frame in frames:
            frame = frame.copy(); frame["instrument_id"] = str(instrument.id); frame["price"] = (frame["price"] * scale[0]).round(instrument.price_precision); frame["size"] = (frame["size"] * scale[1]).round(instrument.size_precision); data.extend(deltas_from_frame(frame, instrument))
    data.sort(key=lambda x: (x.ts_init, str(x.instrument_id)))
    engine = BacktestEngine(BacktestEngineConfig(trader_id=TraderId.from_str("LATTICE-L99-RECEIPT-001")))
    engine.add_venue(venue=BINANCE_VENUE, oms_type=OmsType.NETTING, account_type=AccountType.CASH, base_currency=None, starting_balances=[Money(1_000_000, Currency.from_str("USDT"))], book_type=BookType.L2_MBP)
    for instrument in instruments: engine.add_instrument(instrument)
    engine.add_data(data)
    live_metadata = live_exchange_info()
    runtime = RuntimeUniverse.from_metadata(live_metadata, requested=("BTCUSDT",))
    strategy = L99Strategy(MultiReceiptConfig(instrument_ids=tuple(str(i.id) for i in instruments)), runtime, live_metadata); engine.add_strategy(strategy); engine.run()
    passed = strategy.events > 0 and strategy.orders_submitted == 0 and [r["result"] for r in strategy.receipts] == [(True, "refreshed"), (False, "orders_remain"), (True, "applied"), (True, "terminal_clean"), (True, "applied")] and runtime.symbols == ()
    print({"gate": "L99_nt_rc4_receipt_only_dynamic_metadata_refresh_reconciliation_failure_injection", "status": "PASS_RECEIPT_ONLY" if passed else "BLOCKED", "native_l2_events": strategy.events, "receipts": strategy.receipts, "final_symbols": runtime.symbols, "execution_client": False, "orders_submitted": strategy.orders_submitted, "evidence_boundary": "NT rc4 native L2 callback with in-process metadata/control-plane failure injection; no venue execution"})
    engine.dispose(); return 0 if passed else 1
if __name__ == "__main__": raise SystemExit(main())
