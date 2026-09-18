#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Project Lattice NT rc4 Sandbox simulated open/close lifecycle."""
from datetime import timedelta
from nautilus_trader.adapters.binance import BinanceDataClientConfig, BinanceDataClientFactory, BinanceEnvironment, BinanceProductType, BinanceSpotMarketDataMode
from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig, SandboxExecutionClientFactory
from nautilus_trader.common import Environment
from nautilus_trader.config import LiveRiskEngineConfig, StrategyConfig
from nautilus_trader.live import LiveNode
from nautilus_trader.model import AccountId, BookType, Currency, InstrumentId, Money, OrderSide, Price, Quantity, TimeInForce, TraderId, Venue
from nautilus_trader.trading import Strategy


def sandbox_lifecycle_status(
    *, entry_post_only: bool, entry_reduce_only: bool, entry_fills: int,
    entry_quantity: float, flatten_reduce_only: bool, flatten_fills: int,
    flatten_quantity: float, position_opened: int, position_closed: int,
    pending_flatten: float, errors: tuple | list,
) -> str:
    if (
        not entry_post_only or entry_reduce_only or entry_fills < 1
        or entry_quantity <= 0.0 or not flatten_reduce_only or flatten_fills < 1
        or abs(flatten_quantity - entry_quantity) > 1e-9
        or position_opened != 1 or position_closed != 1
        or abs(pending_flatten) > 1e-9 or errors
    ):
        return "BLOCKED"
    return "PASS_LOCAL_SANDBOX"

INSTRUMENT_ID = InstrumentId.from_str("BTCUSDT.BINANCE")
TRADER_ID = TraderId.from_str("LATTICE-SANDBOX-FLAT-001")
ACCOUNT_ID = AccountId.from_str("BINANCE-LATTICE-SANDBOX-FLAT-001")


class Config(StrategyConfig):
    _CUSTOM_FIELDS = ()


class SandboxOpenCloseStrategy(Strategy):
    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.book_deltas = 0
        self.entry = None
        self.flatten = None
        self.flatten_orders: dict[object, float] = {}
        self.entry_submitted = 0
        self.entry_filled = 0
        self.flatten_submitted = 0
        self.flatten_filled = 0
        self.entry_filled_quantity = 0.0
        self.flatten_filled_quantity = 0.0
        self.flatten_pending_quantity = 0.0
        self.flatten_reduce_only_seen = False
        self.position_opened = 0
        self.position_closed = 0
        self.maker_fills = 0
        self.taker_fills = 0
        self.total_commission = 0.0
        self.errors: list[str] = []

    def on_start(self) -> None:
        self.subscribe_book_deltas(INSTRUMENT_ID, BookType.L2_MBP, managed=True)
        self.subscribe_trades(INSTRUMENT_ID)
        self.clock.set_timer(
            name="lattice_sandbox_flatten_stop",
            interval=timedelta(seconds=20),
            callback=self._stop_timer,
            fire_immediately=False,
        )

    def _stop_timer(self, _event=None) -> None:
        self.shutdown_system("bounded sandbox open-close lifecycle complete")

    def on_book_deltas(self, _deltas) -> None:
        self.book_deltas += 1

    def on_trade(self, _trade) -> None:
        if self.entry is not None:
            return
        book = self.cache.order_book(INSTRUMENT_ID)
        if book is None:
            return
        ask = book.best_ask_price()
        bid = book.best_bid_price()
        if ask is None or bid is None:
            return
        try:
            self.entry = self.order_factory.limit(
                instrument_id=INSTRUMENT_ID,
                order_side=OrderSide.BUY,
                quantity=Quantity.from_str("0.00100"),
                price=bid,
                time_in_force=TimeInForce.GTC,
                post_only=True,
            )
            self.entry_submitted += 1
            self.submit_order(self.entry)
        except Exception as error:
            self.errors.append(f"entry:{type(error).__name__}:{error}")

    def on_order_submitted(self, event) -> None:
        if self.flatten is not None and event.client_order_id in self.flatten_orders:
            self.flatten_submitted += 1
            self.flatten_reduce_only_seen = True

    def _submit_flatten_remaining(self) -> None:
        pending = sum(self.flatten_orders.values())
        remaining = self.entry_filled_quantity - self.flatten_filled_quantity - pending
        if remaining <= 1e-9:
            return
        self.flatten_pending_quantity += remaining
        self.flatten = self.order_factory.market(
            instrument_id=INSTRUMENT_ID,
            order_side=OrderSide.SELL,
            quantity=Quantity.from_str(f"{remaining:.5f}"),
            reduce_only=True,
        )
        self.submit_order(self.flatten)
        self.flatten_orders[self.flatten.client_order_id] = remaining

    def on_order_filled(self, event) -> None:
        self.total_commission += float(event.commission.as_decimal())
        if str(event.liquidity_side) == "MAKER":
            self.maker_fills += 1
        elif str(event.liquidity_side) == "TAKER":
            self.taker_fills += 1
        if self.entry is not None and event.client_order_id == self.entry.client_order_id:
            self.entry_filled += 1
            self.entry_filled_quantity += float(event.last_qty)
            self._submit_flatten_remaining()
        elif event.client_order_id in self.flatten_orders:
            fill_quantity = float(event.last_qty)
            self.flatten_filled += 1
            self.flatten_filled_quantity += fill_quantity
            self.flatten_pending_quantity = max(
                0.0, self.flatten_pending_quantity - fill_quantity
            )
            self.flatten_orders[event.client_order_id] -= fill_quantity
            if self.flatten_orders[event.client_order_id] <= 1e-9:
                del self.flatten_orders[event.client_order_id]
                self.flatten = None
            self._submit_flatten_remaining()

    def on_position_opened(self, _event) -> None:
        self.position_opened += 1

    def on_position_closed(self, _event) -> None:
        self.position_closed += 1

    def on_order_rejected(self, event) -> None:
        self.errors.append(f"rejected:{event}")

    def on_stop(self) -> None:
        print({
            "phase": "L9 Project Lattice NT rc4 Sandbox simulated open-close",
            "instrument": str(INSTRUMENT_ID),
            "book_deltas": self.book_deltas,
            "entry_submitted": self.entry_submitted,
            "entry_filled": self.entry_filled,
            "flatten_submitted": self.flatten_submitted,
            "flatten_filled": self.flatten_filled,
            "position_opened": self.position_opened,
            "position_closed": self.position_closed,
            "entry_filled_quantity": self.entry_filled_quantity,
            "flatten_pending_quantity": 0.0 if abs(self.flatten_pending_quantity) <= 1e-9 else self.flatten_pending_quantity,
            "flatten_filled_quantity": self.flatten_filled_quantity,
            "maker_fills": self.maker_fills,
            "taker_fills": self.taker_fills,
            "total_commission": self.total_commission,
            "entry_post_only": None if self.entry is None else bool(getattr(self.entry, "is_post_only", False)),
            "flatten_reduce_only": self.flatten_reduce_only_seen,
            "errors": self.errors,
            "status": sandbox_lifecycle_status(
                entry_post_only=False if self.entry is None else bool(getattr(self.entry, "is_post_only", False)),
                entry_reduce_only=False if self.entry is None else bool(getattr(self.entry, "is_reduce_only", False)),
                entry_fills=self.entry_filled,
                entry_quantity=self.entry_filled_quantity,
                flatten_reduce_only=self.flatten_reduce_only_seen,
                flatten_fills=self.flatten_filled,
                flatten_quantity=self.flatten_filled_quantity,
                position_opened=self.position_opened,
                position_closed=self.position_closed,
                pending_flatten=self.flatten_pending_quantity,
                errors=self.errors,
            ),
            "evidence_boundary": "NT rc4 Sandbox simulated market open and explicit reduce-only close; no real credentials or venue order.",
        }, flush=True)


def main() -> int:
    node = (
        LiveNode.builder("LATTICE-SANDBOX-FLAT-001", TRADER_ID, Environment.SANDBOX)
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
    node.add_strategy(SandboxOpenCloseStrategy(Config()))
    node.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
