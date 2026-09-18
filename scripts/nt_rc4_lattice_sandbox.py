#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice NT rc4 Sandbox receipt-only strategy.

The simulated execution client is registered, but this strategy never submits
orders. Public data only; no credentials or real funds.
"""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "target/release"))

import lattice_py
from nautilus_trader.adapters.binance import BinanceDataClientConfig
from nautilus_trader.adapters.binance import BinanceDataClientFactory
from nautilus_trader.adapters.binance import BinanceEnvironment
from nautilus_trader.adapters.binance import BinanceProductType
from nautilus_trader.adapters.binance import BinanceSpotMarketDataMode
from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig
from nautilus_trader.adapters.sandbox import SandboxExecutionClientFactory
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import AccountId, BookType, Currency, InstrumentId, Money, TraderId, Venue
from nautilus_trader.trading import Strategy

INSTRUMENT_ID = InstrumentId.from_str("BTCUSDT.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-SANDBOX-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-SANDBOX-001")


class LatticeSandboxConfig(StrategyConfig):
    _CUSTOM_FIELDS = ()


class LatticeSandboxStrategy(Strategy):
    def __init__(self, config: LatticeSandboxConfig) -> None:
        super().__init__(config)
        self.book_deltas = 0
        self.native_ready = False
        self.computation_updates = 0
        self.admission_updates = 0
        self.admission_rejections = 0
        self.orders_submitted = 0
        self.errors: list[str] = []

    def on_start(self) -> None:
        self.subscribe_book_deltas(INSTRUMENT_ID, BookType.L2_MBP, managed=True)

    def on_book_deltas(self, deltas) -> None:
        self.book_deltas += 1
        book = self.cache.order_book(INSTRUMENT_ID)
        if book is None:
            return
        bid = book.best_bid_price()
        ask = book.best_ask_price()
        if bid is None or ask is None or float(bid) >= float(ask):
            return
        self.native_ready = True
        bid_px = float(bid)
        ask_px = float(ask)
        try:
            lattice_py.compute_upstream_as_quotes(
                (bid_px + ask_px) / 2.0, 0.0, 0.1, 0.2, 3_600_000, 1.5
            )
            self.computation_updates += 1
            admission = lattice_py.admit_quote(
                str(INSTRUMENT_ID),
                (bid_px + ask_px) / 2.0,
                0.001,
                True,
                False,
                0.0,
                0.0,
                0.0,
                (bid_px + ask_px) / 2.0,
                1_000.0,
                1_000.0,
                8.0,
                2.0,
                1.0,
                3.0,
            )
            if admission == "allowed":
                self.admission_updates += 1
            else:
                self.admission_rejections += 1
        except Exception as error:
            self.errors.append(f"{type(error).__name__}: {error}")

    def submit_order(self, *args, **kwargs) -> None:
        self.orders_submitted += 1
        raise AssertionError("Sandbox receipt-only strategy attempted order submission")

    def on_stop(self) -> None:
        print({
            "phase": "L9 Project Lattice NT rc4 Sandbox receipt-only",
            "instrument": str(INSTRUMENT_ID),
            "book_deltas": self.book_deltas,
            "native_ready": self.native_ready,
            "computation_updates": self.computation_updates,
            "admission_updates": self.admission_updates,
            "admission_rejections": self.admission_rejections,
            "orders_submitted": self.orders_submitted,
            "errors": self.errors,
            "status": "PASS" if self.book_deltas > 0 and self.native_ready and self.computation_updates > 0 and self.admission_updates > 0 and not self.errors and self.orders_submitted == 0 else "BLOCKED",
            "evidence_boundary": "Project Lattice NT rc4 Environment.SANDBOX receipt-only strategy with simulated execution client; no order submission.",
        }, flush=True)


def main() -> int:
    node = (
        LiveNode.builder("LATTICE-SANDBOX-001", TRADER_ID, Environment.SANDBOX)
        .with_reconciliation(reconciliation=True)
        .with_risk_engine_config(LiveRiskEngineConfig(bypass=True))
        .add_data_client(
            None,
            BinanceDataClientFactory(),
            BinanceDataClientConfig(
                product_type=BinanceProductType.SPOT,
                environment=BinanceEnvironment.LIVE,
                spot_market_data_mode=BinanceSpotMarketDataMode.Json,
            ),
        )
        .add_simulated_exec_client(
            "BINANCE",
            SandboxExecutionClientFactory(),
            SandboxExecutionClientConfig(
                venue=Venue.from_str("BINANCE"),
                starting_balances=[Money(100_000.0, Currency.from_str("USDT"))],
                account_id=ACCOUNT_ID,
            ),
        )
        .build()
    )
    strategy = LatticeSandboxStrategy(LatticeSandboxConfig())
    node.add_strategy(strategy)
    node.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
