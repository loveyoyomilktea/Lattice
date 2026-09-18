#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice NT rc4 Sandbox maker order lifecycle.

Execution is simulated locally by NT SandboxExecutionClient; no credentials
and no real venue order are used.
"""
from __future__ import annotations

import sys
from datetime import timedelta
from nautilus_trader.adapters.binance import BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment, BinanceProductType, BinanceSpotMarketDataMode
from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import AccountId, BookType, Currency, InstrumentId, Money, OrderSide, Price, Quantity, TimeInForce, TraderId, Venue
from nautilus_trader.trading import Strategy

sys.path.insert(0, "/root/nt-v2-market-maker/target/release")
import lattice_py

INSTRUMENT_ID = InstrumentId.from_str("BTCUSDT.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-SANDBOX-ORDER-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-SANDBOX-ORDER-001")


def compute_sandbox_quote(bid_px: float, ask_px: float, bid_size: float, ask_size: float, sequence: int) -> dict[str, float]:
    mid = (bid_px + ask_px) / 2.0
    return lattice_py.compute_signal_quote_plan(
        str(INSTRUMENT_ID),
        [(bid_px, bid_size, ask_px, ask_size)],
        sequence,
        sequence,
        [mid],
        sequence,
        0,
        None,
        None,
        None,
        None,
        None,
        None,
        0.0,
        mid,
        1.0,
        1.0,
        0.1,
        1.0,
        0.0002,
        0.0002,
        0.01,
        0.001,
        0.0,
        0.0,
        0.0,
        0.0,
    )


def request_sandbox_shutdown(strategy: Strategy, reason: str) -> None:
    """Terminate the LiveNode after the bounded simulated lifecycle."""
    strategy.shutdown_system(reason)


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ()


class SandboxMakerStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.order = None
        self.book_deltas = 0
        self.submit_requests = 0
        self.submitted = 0
        self.accepted = 0
        self.canceled = 0
        self.filled = 0
        self.rejected = 0
        self.unified_quote_updates = 0
        self.quote_errors = 0
        self.post_only = False
        self.reduce_only = False
        self.errors: list[str] = []
        self.cancel_requested = False

    def on_start(self) -> None:
        self.subscribe_book_deltas(INSTRUMENT_ID, BookType.L2_MBP, managed=True)
        self.clock.set_timer(
            name="lattice_sandbox_order_stop",
            interval=timedelta(seconds=20),
            callback=self._stop_timer,
            fire_immediately=False,
        )

    def _stop_timer(self, _event=None) -> None:
        request_sandbox_shutdown(self, "bounded sandbox maker lifecycle complete")

    def on_book_deltas(self, _deltas) -> None:
        self.book_deltas += 1
        if self.order is not None:
            if self.accepted > 0 and not self.cancel_requested and not self.order.is_closed:
                self.cancel_requested = True
                self.cancel_order(self.order.client_order_id)
            return
        book = self.cache.order_book(INSTRUMENT_ID)
        if book is None:
            return
        bid = book.best_bid_price()
        ask = book.best_ask_price()
        if bid is None or ask is None or float(bid) >= float(ask):
            return
        try:
            bids, asks = tuple(book.bids()), tuple(book.asks())
            plan = compute_sandbox_quote(
                float(bid), float(ask), float(bids[0].size()), float(asks[0].size()), self.book_deltas,
            )
            self.unified_quote_updates += 1
            self.order = self.order_factory.limit(
                instrument_id=INSTRUMENT_ID,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.00100"),
                price=Price.from_str(f"{plan['bid_price']:.2f}"),
                time_in_force=TimeInForce.GTC,
                post_only=True,
            )
            self.post_only = bool(self.order.is_post_only)
            self.reduce_only = bool(self.order.is_reduce_only)
            self.submit_requests += 1
            self.submit_order(self.order)
        except Exception as error:
            self.quote_errors += 1
            self.errors.append(f"quote_or_submit:{type(error).__name__}:{error}")

    def on_order_submitted(self, _event) -> None:
        self.submitted += 1

    def on_order_accepted(self, _event) -> None:
        self.accepted += 1

    def on_order_canceled(self, _event) -> None:
        self.canceled += 1

    def on_order_filled(self, _event) -> None:
        self.filled += 1

    def on_order_rejected(self, event) -> None:
        self.rejected += 1
        self.errors.append(f"rejected:{event}")

    def on_stop(self) -> None:
        if self.order is not None and not self.order.is_closed:
            try:
                self.cancel_order(self.order.client_order_id)
            except Exception as error:
                self.errors.append(f"cancel:{type(error).__name__}:{error}")
        print({
            "phase": "L9 Project Lattice NT rc4 Sandbox maker lifecycle",
            "instrument": str(INSTRUMENT_ID),
            "book_deltas": self.book_deltas,
            "submit_requests": self.submit_requests,
            "submitted": self.submitted,
            "accepted": self.accepted,
            "canceled": self.canceled,
            "filled": self.filled,
            "rejected": self.rejected,
            "unified_quote_updates": self.unified_quote_updates,
            "quote_errors": self.quote_errors,
            "post_only": self.post_only,
            "reduce_only": self.reduce_only,
            "errors": self.errors,
            "status": "PASS" if self.book_deltas > 0 and self.unified_quote_updates > 0 and self.quote_errors == 0 and self.submit_requests == 1 and self.submitted == 1 and self.accepted == 1 and self.canceled == 1 and self.filled == 0 and self.rejected == 0 and self.post_only and not self.reduce_only and not self.errors else "BLOCKED",
            "evidence_boundary": "NT rc4 Sandbox simulated maker submit/accept/cancel only; no real credentials or venue order.",
        }, flush=True)


def main() -> int:
    node = (
        LiveNode.builder("LATTICE-SANDBOX-ORDER-001", TRADER_ID, Environment.SANDBOX)
        .with_reconciliation(reconciliation=False)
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
    node.add_strategy(SandboxMakerStrategy(Config()))
    node.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
