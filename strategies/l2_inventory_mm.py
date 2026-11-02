"""Native NETTING transport skeleton. Pricing/admission/diff belong to NettingService.

The installed NT wheel dispatches on_quote/on_trade (not *_tick). Only accepted
NT L2 callbacks may request a plan. No Python order ledger or pricing fallback.
The service is an explicit injection seam; no native model is fabricated here.
"""
from dataclasses import dataclass
from bridge.native_book_projection import read_native_book
from decimal import Decimal
from typing import Any, Protocol, runtime_checkable
from types import SimpleNamespace

from nautilus_trader.model import (
    BookType, ClientOrderId, InstrumentId, OmsType, OrderSide, Price, Quantity,
    StrategyId, TimeInForce, InstrumentStatus,
)
from nautilus_trader.trading import Strategy, StrategyConfig
from nautilus_trader.common import SocketState


@dataclass(frozen=True, slots=True)
class QuoteRequest:
    instrument: Any
    book: Any  # NT Cache authoritative L2, never a Python mirror.
    net_position: Decimal  # One signed NT portfolio q, shared by both sides.
    open_orders: tuple[Any, ...]
    inflight_orders: tuple[Any, ...]
    ts_event: int
    runtime_universe: Any  # The exact persistent owner, never reconstructed.
    quote_ts_ns: int | None = None
    l2_ts_ns: int | None = None


@dataclass(frozen=True, slots=True)
class LimitIntent:
    side: OrderSide
    price: Price
    quantity: Quantity
    reduce_only: bool = False


@dataclass(frozen=True, slots=True)
class ModifyIntent:
    client_order_id: ClientOrderId
    price: Price
    quantity: Quantity


@dataclass(frozen=True, slots=True)
class CancelIntent:
    client_order_id: ClientOrderId


@dataclass(frozen=True, slots=True)
class QuotePlan:
    actions: tuple[LimitIntent | ModifyIntent | CancelIntent, ...]
    cache_generation: int | None = None
    decision_ts_ns: int | None = None


@runtime_checkable
class NettingService(Protocol):
    """Parent-owned bridge contract; unavailable/invalid service fails closed.

    quote owns native model invocation, risk, precision, admission and quote diff.
    It must not return new exposure without its native risk/reconciliation gates.
    L1/trades are observations only. All lifecycle truth remains in NT Cache.
    """
    def observe_quote(self, quote: Any) -> None: ...
    account_id: Any
    def observe_trade(self, trade: Any) -> None: ...
    def observe_accepted(self, event: Any) -> None: ...
    def observe_fill(self, event: Any) -> None: ...
    def quote(self, request: QuoteRequest) -> QuotePlan: ...


class L2InventoryMM(Strategy):
    def __new__(cls, instrument_ids, runtime_universe, native_quote_owner,
                *, strategy_id='LATTICE-ORDER-001', execution_enabled=False,
                controller=None, observability=None, runtime_io=None):
        # Native manage_stop=True ALWAYS calls market_exit, which flattens.
        # Preserve positions: NT stop + explicit cache-owned cancellations only.
        return super().__new__(cls, StrategyConfig(
            strategy_id=StrategyId.from_str(strategy_id), oms_type=OmsType.NETTING,
            manage_stop=False, market_exit_reduce_only=True,
        ))

    def __init__(self, instrument_ids, runtime_universe, native_quote_owner,
                 *, strategy_id='LATTICE-ORDER-001', execution_enabled=False,
                 controller=None, observability=None, runtime_io=None):
        super().__init__(self.config)
        ids = tuple(InstrumentId.from_str(str(value)) for value in instrument_ids)
        if len(ids) == 0 or len(set(ids)) != len(ids):
            raise ValueError('instrument_ids must be nonempty and unique')
        self.instrument_ids = ids
        self._symbols = {iid: str(iid).split('-PERP.')[0] for iid in ids}
        self.runtime_universe = runtime_universe
        self.native_quote_owner = native_quote_owner
        self.account_id = None if native_quote_owner is None else native_quote_owner.account_id
        self.execution_enabled = execution_enabled
        self.controller = controller
        self.observability = observability
        self.runtime_io = runtime_io
        self._subscribed = set()
        self._subscriptions_started = False
        self.ready_status = {iid: False for iid in ids}
        self._subscription_queue = []
        self._inflight_batch = ()
        self._ready_batch = set()
        self._snapshot_seen = set()
        self._batch_advance_pending = False
        self.batch_size = 3
        # Observed callbacks only; no synthetic freshness/readiness defaults.
        self.last_observed: dict[tuple[InstrumentId, str], int] = {}
        self.readiness_reasons = {}
        if native_quote_owner is not None:
            self.require_quote_service()

    def require_quote_service(self) -> NettingService:
        owner = self.native_quote_owner
        if owner is None:
            raise RuntimeError('native quote service is required before startup')
        if not isinstance(owner, NettingService) or not all(
            callable(getattr(owner, name, None))
            for name in ('quote', 'observe_quote', 'observe_trade', 'observe_accepted', 'observe_fill')
        ):
            raise TypeError('native quote service must implement NettingService')
        return owner

    def on_start(self):
        service = self.require_quote_service()
        self.subscribe_socket_state()
        bind = getattr(service, 'bind', None)
        if callable(bind):
            bind(self)
        if self.controller is not None:
            self.controller.start()
        self._subscriptions_started = True
        self._subscription_queue = list(self.instrument_ids)
        self._start_next_subscription_batch()
        from datetime import timedelta
        self.clock.set_timer(name='lattice-runtime-io', interval=timedelta(milliseconds=100),
                             callback=lambda event: self._on_runtime_timer())

    def _on_runtime_timer(self):
        self._advance_subscription_batch()
        L2InventoryMM._pump_runtime_io(self)

    def _start_next_subscription_batch(self):
        if self._inflight_batch or not self._subscription_queue:
            return
        batch = tuple(self._subscription_queue[:self.batch_size])
        del self._subscription_queue[:len(batch)]
        self._inflight_batch = batch
        for iid in batch:
            self.subscribe_instrument_status(iid)
            self.subscribe_quotes(iid)
            self.subscribe_trades(iid)
            self.subscribe_book_deltas(iid, BookType.L2_MBP, managed=True)
            self.subscribe_book_at_interval(iid, BookType.L2_MBP, 1000)
            self._subscribed.add(iid)

    def enqueue_static_scope(self, instrument_ids):
        ids = tuple(InstrumentId.from_str(str(iid)) for iid in instrument_ids)
        if not ids or len(ids) != len(set(ids)):
            raise ValueError('static instrument_ids must be nonempty and unique')
        if self._subscriptions_started:
            if ids != self.instrument_ids:
                raise RuntimeError('static scope changes require safe stop and process restart')
            return
        if set(ids) != set(self.instrument_ids):
            raise ValueError('restored manifest instruments differ from static config')
        self._subscription_queue = [iid for iid in ids if iid not in self._subscribed]
        self.ready_status = {iid: False for iid in ids}
        self._snapshot_seen.clear()
        self._inflight_batch = ()
        self._ready_batch.clear()
        self._batch_advance_pending = False

    def validate_static_manifest(self, instrument_ids):
        ids = tuple(InstrumentId.from_str(str(iid)) for iid in instrument_ids)
        if ids != self.instrument_ids:
            raise RuntimeError('static scope changes require safe stop and process restart')
        return True
    def _mark_ready_if_valid(self, iid):
        if iid not in self._inflight_batch or self.ready_status.get(iid) or iid not in self._snapshot_seen:
            return
        book = read_native_book(self.cache, iid)
        if book is None or book.best_bid_price() is None or book.best_ask_price() is None:
            return
        if Decimal(str(book.best_bid_price())) <= 0 or Decimal(str(book.best_ask_price())) <= 0:
            return
        if Decimal(str(book.best_bid_price())) >= Decimal(str(book.best_ask_price())):
            return
        if book.snapshot.get('update_count', 0) <= 0:
            return
        self.ready_status[iid] = True
        self._ready_batch.add(iid)
        if self._ready_batch == set(self._inflight_batch):
            self._inflight_batch = ()
            self._ready_batch.clear()
            self._batch_advance_pending = True

    def _advance_subscription_batch(self):
        if self._batch_advance_pending:
            self._batch_advance_pending = False
            self._start_next_subscription_batch()
    @staticmethod
    def _pump_runtime_io(strategy):
        pump = getattr(getattr(strategy, 'runtime_io', None), 'pump', None)
        if callable(pump):
            pump()

    def on_quote(self, quote):
        if quote.instrument_id not in self._symbols:
            return
        if not self.ready_status.get(quote.instrument_id, False):
            return
        self.last_observed[(quote.instrument_id, 'quote')] = int(quote.ts_event)
        from strategies.netting_service import PendingMarketData
        try:
            self.require_quote_service().observe_quote(quote)
        except PendingMarketData as exc:
            self.last_readiness_reason = str(exc)
            L2InventoryMM._record_readiness(self, quote.instrument_id, str(exc))
            L2InventoryMM._cancel_owned_makers(self, quote.instrument_id)
            return
        self._decide_quote(quote.instrument_id, int(quote.ts_event))

    def on_socket_state(self, event):
        endpoint = event.endpoint
        base = 'binance-futures-market-streams'
        if (endpoint != base and not (endpoint.startswith(base + '-') and endpoint[len(base) + 1:].isdigit())):
            return
        if event.state != SocketState.DISCONNECTED:
            return
        for iid in self._symbols:
            self.ready_status[iid] = False
        self._snapshot_seen.clear()
        self._ready_batch.clear()
        self._inflight_batch = ()
        self._subscription_queue.clear()
        self._batch_advance_pending = False
        for iid in self._symbols:
            L2InventoryMM._cancel_owned_makers(self, iid)

    def _trading_status_ready(self, iid):
        # DataEngine updates the original NT Cache before callback delivery.
        # Status is persistent exchange state, NOT a quote with a short TTL.
        reader = getattr(getattr(self, 'cache', None), 'instrument_status', None)
        status = reader(iid) if callable(reader) else None
        reason = None
        if status is None:
            reason = 'NT_INSTRUMENT_STATUS_PENDING'
        elif not isinstance(status, InstrumentStatus) or status.is_trading is not True:
            reason = 'NT_INSTRUMENT_NOT_TRADING'
        if reason is not None:
            self.last_readiness_reason = reason
            L2InventoryMM._record_readiness(self, iid, reason)
            L2InventoryMM._cancel_owned_makers(self, iid)
            return False
        return True

    def on_instrument_status(self, status):
        L2InventoryMM._pump_runtime_io(self)
        if status.instrument_id not in self._symbols:
            return
        self.last_observed[(status.instrument_id, 'instrument_status')] = int(status.ts_event)
        # Observation only: never mirror callback state or overwrite native Cache.
        L2InventoryMM._trading_status_ready(self, status.instrument_id)

    def on_trade(self, trade):
        L2InventoryMM._pump_runtime_io(self)
        if trade.instrument_id not in self._symbols:
            return
        self.last_observed[(trade.instrument_id, 'trade')] = int(trade.ts_event)
        self.require_quote_service().observe_trade(trade)

    def on_order_accepted(self, event):
        self.require_quote_service().observe_accepted(event)
        observer = getattr(self, 'observability', None)
        if observer is not None:
            observer.observe_accepted(event)

    def on_order_filled(self, event):
        self.require_quote_service().observe_fill(event)
        observer = getattr(self, 'observability', None)
        if observer is not None:
            observer.observe_fill(event)

    def on_book(self, book):
        iid = book.instrument_id
        if iid not in self._symbols:
            return
        self.last_observed[(iid, 'l2')] = int(book.ts_event)
        self._mark_ready_if_valid(iid)

    def on_book_deltas(self, deltas):
        iid = deltas.instrument_id
        if iid not in self._symbols:
            return
        self.last_observed[(iid, 'l2')] = int(deltas.ts_event)
        if any(int(delta.flags) & 32 for delta in deltas.deltas):
            self._snapshot_seen.add(iid)

    def _record_readiness(self, iid, reason):
        if not hasattr(self, 'readiness_reasons'):
            self.readiness_reasons = {}
        if self.readiness_reasons.get(iid) == reason:
            return
        self.readiness_reasons[iid] = reason
        observer = getattr(self, 'observability', None)
        if observer is not None:
            observer.observe_readiness(iid, reason)

    def _cancel_owned_makers(self, iid):
        """Project ownership from NT Cache only; never flatten positions."""
        cache = getattr(self, 'cache', None)
        account = getattr(self, 'account_id', None)
        if cache is None or account is None or not getattr(self, 'execution_enabled', False):
            return
        rows = tuple(cache.orders_open(instrument_id=iid, strategy_id=self.strategy_id))
        rows += tuple(cache.orders_inflight(instrument_id=iid, strategy_id=self.strategy_id))
        seen = set()
        for order in rows:
            if (order.account_id == account and order.strategy_id == self.strategy_id
                    and getattr(order, 'is_post_only', False)
                    and order.client_order_id not in seen):
                seen.add(order.client_order_id)
                self.cancel_order(order.client_order_id)

    def _dispatch_cut_current(self, plan, request):
        """Use the original native economic generation, never a Python ledger."""
        if hasattr(request, 'instrument') and not L2InventoryMM._trading_status_ready(self, request.instrument.id):
            return False
        generation = getattr(self.cache, 'state_generation', None)
        now = self.clock.timestamp_ns()
        max_age = self.require_quote_service().max_age_ms * 1_000_000
        quote_reader = getattr(self.cache, 'quote', None)
        quote = (quote_reader(request.instrument.id)
                 if callable(quote_reader) and hasattr(request, 'instrument') else None)
        if (getattr(request, 'quote_ts_ns', None) is None or quote is None
                or quote.ts_event != request.quote_ts_ns
                or not 0 <= now - quote.ts_event <= max_age
                or getattr(request, 'l2_ts_ns', None) is None
                or (getattr(self, 'last_observed', {}).get((request.instrument.id, 'l2'),
                                                         request.l2_ts_ns) != request.l2_ts_ns)
                or not 0 <= now - request.l2_ts_ns <= max_age):
            return False
        return (callable(generation) and type(plan.cache_generation) is int
                and generation() == plan.cache_generation
                and type(plan.decision_ts_ns) is int
                and 0 <= now - plan.decision_ts_ns <= max_age)

    def _inactive_permitted(self, iid, epoch):
        permit = getattr(self.runtime_universe, 'admitted_inactive_passive_reduce_only', None)
        return callable(permit) and permit(self._symbols[iid], epoch, True, True) is True

    def _persistence_ready(self):
        controller = getattr(self, 'controller', None)
        ready = getattr(controller, 'persistence_ready', None)
        return callable(ready) and ready() is True

    def _controller_ready(self, iid):
        ready = getattr(getattr(self, 'controller', None), 'ready', None)
        return callable(ready) and ready(self._symbols[iid]) is True

    def _decide_quote(self, iid, ts_event):
        if iid not in self._symbols:
            return
        if not self.ready_status.get(iid, False):
            L2InventoryMM._record_readiness(self, iid, 'STATIC_BATCH_WARMING')
            L2InventoryMM._cancel_owned_makers(self, iid)
            return
        service = self.require_quote_service()
        inactive = not self.runtime_universe.admitted(self._symbols[iid])
        if not inactive and not L2InventoryMM._controller_ready(self, iid):
            L2InventoryMM._record_readiness(self, iid, 'NATIVE_CHECKPOINT_NOT_READY')
            L2InventoryMM._cancel_owned_makers(self, iid)
            return
        if (inactive
                and not (L2InventoryMM._persistence_ready(self)
                         and callable(getattr(self.runtime_universe, 'admitted_inactive_passive_reduce_only', None))
                         and L2InventoryMM._inactive_permitted(self, iid, L2InventoryMM._member_epoch(self, iid)))):
            L2InventoryMM._record_readiness(self, iid, 'RUNTIME_UNIVERSE_NOT_ADMITTED')
            L2InventoryMM._cancel_owned_makers(self, iid)
            return
        inactive_epoch = L2InventoryMM._member_epoch(self, iid) if inactive else None
        inactive_version = self.runtime_universe.universe_version() if inactive else None
        if not L2InventoryMM._trading_status_ready(self, iid):
            return
        book = read_native_book(self.cache, iid)
        instrument = self.cache.instrument(iid)
        if book is None or instrument is None:
            L2InventoryMM._record_readiness(self, iid, 'NT_BOOK_OR_INSTRUMENT_UNAVAILABLE')
            L2InventoryMM._cancel_owned_makers(self, iid)
            return
        # Never substitute zero inventory for an unavailable NT portfolio.
        q = self.portfolio.net_position(iid, account_id=service.account_id)
        if q is None:
            raise RuntimeError('NT net position unavailable; quote denied')
        request = QuoteRequest(
            instrument=instrument, book=book, net_position=Decimal(str(q)),
            open_orders=tuple(self.cache.orders_open(instrument_id=iid, strategy_id=self.strategy_id)),
            inflight_orders=tuple(self.cache.orders_inflight(instrument_id=iid, strategy_id=self.strategy_id)),
            ts_event=(self.clock.timestamp_ns() if getattr(self, 'clock', None) is not None else ts_event),
            runtime_universe=self.runtime_universe,
            quote_ts_ns=(self.cache.quote(iid).ts_event
                         if callable(getattr(self.cache, 'quote', None)) and self.cache.quote(iid) is not None else None),
            l2_ts_ns=self.last_observed.get((iid, 'l2')),
        )
        from strategies.netting_service import PendingMarketData
        try:
            plan = service.quote(request)
        except PendingMarketData as exc:
            self.last_readiness_reason = str(exc)
            L2InventoryMM._record_readiness(self, iid, str(exc))
            L2InventoryMM._cancel_owned_makers(self, iid)
            return
        if inactive and (L2InventoryMM._member_epoch(self, iid) != inactive_epoch
                         or self.runtime_universe.universe_version() != inactive_version
                         or not L2InventoryMM._persistence_ready(self)
                         or not L2InventoryMM._inactive_permitted(self, iid, inactive_epoch)):
            return
        self.validate_plan(plan, request)
        L2InventoryMM._record_readiness(self, iid, 'READY')
        if self.execution_enabled:
            if inactive and (L2InventoryMM._member_epoch(self, iid) != inactive_epoch
                             or self.runtime_universe.universe_version() != inactive_version
                             or not L2InventoryMM._persistence_ready(self)
                             or not L2InventoryMM._inactive_permitted(self, iid, inactive_epoch)):
                return
            self.execute_plan(plan, request)

    @staticmethod
    def validate_plan(plan: QuotePlan, request: QuoteRequest) -> None:
        if not isinstance(plan, QuotePlan) or not isinstance(plan.actions, tuple):
            raise TypeError('quote service must return a typed QuotePlan')
        owned = {order.client_order_id for order in request.open_orders + request.inflight_orders}
        for action in plan.actions:
            if not isinstance(action, (LimitIntent, ModifyIntent, CancelIntent)):
                raise TypeError('unrecognized quote action')
            if isinstance(action, (CancelIntent, ModifyIntent)) and action.client_order_id not in owned:
                raise ValueError('quote action references an order not owned in NT Cache')
            if isinstance(action, (LimitIntent, ModifyIntent)):
                if not isinstance(action.price, Price) or not isinstance(action.quantity, Quantity):
                    raise TypeError('quote price/quantity must be native NT types')
                if action.price.as_decimal() <= 0 or action.quantity.as_decimal() <= 0:
                    raise ValueError('quote price/quantity must be positive')
            if isinstance(action, LimitIntent) and action.side not in (OrderSide.BUY, OrderSide.SELL):
                raise ValueError('quote side must be BUY or SELL')

    def execute_plan(self, plan: QuotePlan, request: QuoteRequest) -> None:
        self.validate_plan(plan, request)  # Entire plan before any command.
        if not self.execution_enabled:
            raise RuntimeError('execution disabled')
        iid = request.instrument.id
        if not self.ready_status.get(iid, False):
            L2InventoryMM._cancel_owned_makers(self, iid)
            raise RuntimeError('static readiness not ready; dispatch denied')
        inactive = not self.runtime_universe.admitted(self._symbols[iid])
        inactive_epoch = None
        if inactive and callable(getattr(self.runtime_universe, 'admitted_inactive_passive_reduce_only', None)):
            inactive_epoch = L2InventoryMM._member_epoch(self, iid)
        if inactive and (inactive_epoch is None or not L2InventoryMM._inactive_permitted(self, iid, inactive_epoch)):
            L2InventoryMM._record_readiness(self, iid, 'RUNTIME_UNIVERSE_NOT_ADMITTED')
            L2InventoryMM._cancel_owned_makers(self, iid)
            raise RuntimeError('RuntimeUniverse admission denied')
        if inactive:
            limits = [a for a in plan.actions if isinstance(a, LimitIntent)]
            if any(isinstance(a, ModifyIntent) for a in plan.actions):
                raise ValueError('inactive modification denied')
            if limits and (len(limits) != len(plan.actions) or request.open_orders or request.inflight_orders
                    or not request.net_position.is_finite() or not request.net_position
                    or any(not a.reduce_only or a.side != (OrderSide.SELL if request.net_position > 0 else OrderSide.BUY)
                           for a in limits)
                    or sum((a.quantity.as_decimal() for a in limits), Decimal(0)) > abs(request.net_position)):
                raise ValueError('invalid inactive passive reduction plan')
        if plan.actions and all(isinstance(action, LimitIntent) for action in plan.actions):
            if inactive and not L2InventoryMM._persistence_ready(self):
                return
            if not inactive and not L2InventoryMM._controller_ready(self, iid):
                return
            if not L2InventoryMM._dispatch_cut_current(self, plan, request):
                return
            epoch = L2InventoryMM._member_epoch(self, iid)
            if inactive and epoch != inactive_epoch:
                return
            observer = getattr(self, 'observability', None)
            if observer is None:
                raise RuntimeError('command evidence observer required; dispatch denied')
            symbol = self._symbols[iid]
            version = self.runtime_universe.universe_version()
            admission = dict(
                runtime_universe_version=version,
                member_epoch=epoch, member_state=self.runtime_universe.member_state(symbol),
                admitted=self.runtime_universe.admitted(symbol),
                cache_generation=plan.cache_generation, decision_ts_ns=plan.decision_ts_ns,
            )
            # QuotePlan is the service's native-gated output, not a fabricated
            # risk-policy dictionary. Record only consumed inputs/output values.
            snapshot = dict(
                instrument_id=str(iid), account_id=str(self.require_quote_service().account_id),
                q=str(request.net_position), mid=str(request.book.midpoint()),
                cache_generation=plan.cache_generation, ts_event=request.ts_event,
                decision_ts_ns=plan.decision_ts_ns, quote_ts_ns=request.quote_ts_ns,
                l2_ts_ns=request.l2_ts_ns, member_epoch=epoch,
                plan=[dict(side=str(a.side), price=str(a.price), quantity=str(a.quantity))
                      for a in plan.actions],
            )
            orders = []
            for level, action in enumerate(plan.actions):
                client_order_id = self.order_factory.generate_client_order_id()
                # Stack-local identity only; NT remains the sole order owner.
                token = observer.pin_dispatch(
                    SimpleNamespace(instrument_id=iid, client_order_id=client_order_id),
                    snapshot={**snapshot, 'side': str(action.side), 'level': level,
                              'price': str(action.price), 'quantity': str(action.quantity)},
                    admission=admission,
                )
                if not token:
                    raise RuntimeError('command evidence rejected; dispatch denied')
                orders.append(self.order_factory.limit(
                    instrument_id=iid, order_side=action.side,
                    client_order_id=client_order_id,
                    quantity=action.quantity, price=action.price,
                    time_in_force=TimeInForce.GTC, post_only=True, reduce_only=action.reduce_only,
                    tags=[f'lattice_member_epoch:{epoch}', f'evidence_ref:{token}'],
                ))
            if ((not self.ready_status.get(iid, False))
                    or (inactive and not L2InventoryMM._persistence_ready(self))
                    or (not inactive and not L2InventoryMM._controller_ready(self, iid))
                    or (not L2InventoryMM._inactive_permitted(self, iid, epoch) if inactive
                        else not self.runtime_universe.admitted(self._symbols[iid]))
                    or L2InventoryMM._member_epoch(self, iid) != epoch
                    or self.runtime_universe.universe_version() != version):
                return
            # Factory/observer callbacks can invalidate the original full-risk
            # cut. Check once immediately before the single native submission.
            if not L2InventoryMM._dispatch_cut_current(self, plan, request):
                return
            self.submit_order_list(orders)
            return
        # Cancel/modify plans never introduce entries against their old cut.
        # Execute every cancellation, even if it advances Cache generation.
        for action in plan.actions:
            if isinstance(action, LimitIntent):
                continue
            if not isinstance(action, CancelIntent):
                if not L2InventoryMM._dispatch_cut_current(self, plan, request):
                    # A prior mutation requires a fresh full-risk plan for any
                    # further modification; cancellations must still drain.
                    continue
                if ((not self.ready_status.get(iid, False))
                        or not self.runtime_universe.admitted(self._symbols[iid])
                        or not L2InventoryMM._controller_ready(self, iid)):
                    L2InventoryMM._cancel_owned_makers(self, iid)
                    continue
            if isinstance(action, CancelIntent):
                self.cancel_order(action.client_order_id)
            elif isinstance(action, ModifyIntent):
                self.modify_order(action.client_order_id, quantity=action.quantity, price=action.price)

    def _member_epoch(self, iid):
        epoch = self.runtime_universe.member_epoch(self._symbols[iid])
        if type(epoch) is not int or not 0 <= epoch < 2**64:
            raise ValueError('native membership epoch must be u64')
        return epoch

    def observed_status(self):
        """Only actual cache/callback observations; no invented ready flags."""
        return {
            str(iid): {
                'callbacks': {kind: timestamp for (key, kind), timestamp in self.last_observed.items() if key == iid},
                'instrument': self.cache.instrument(iid),
                'book': read_native_book(self.cache, iid),
                'orders': tuple(self.cache.orders_open(instrument_id=iid, strategy_id=self.strategy_id)),
                'positions': tuple(self.cache.positions_open(instrument_id=iid)),
            } for iid in self.instrument_ids
        }

    def runtime_universe_command(self, command):
        # Full durable membership/epoch/reconciliation protocol is parent-owned.
        # Never substitute add_cold -> activate(True), or invent a control socket.
        if self.controller is None:
            raise RuntimeError('canonical persistent universe controller is required')
        if self.controller.runtime_universe is not self.runtime_universe:
            raise RuntimeError('controller must share the exact RuntimeUniverse owner')
        return self.controller.runtime_universe_command(command)

    def on_stop(self):
        self.clock.cancel_timer('lattice-runtime-io')
        # Native cache is the only ownership ledger. Positions intentionally kept.
        for iid in self.instrument_ids:
            orders = tuple(self.cache.orders_open(instrument_id=iid, strategy_id=self.strategy_id))
            orders += tuple(self.cache.orders_inflight(instrument_id=iid, strategy_id=self.strategy_id))
            for order_id in dict.fromkeys(order.client_order_id for order in orders):
                self.cancel_order(order_id)
