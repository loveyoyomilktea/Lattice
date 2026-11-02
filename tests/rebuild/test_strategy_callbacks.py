from types import SimpleNamespace
import pytest
from strategies.l2_inventory_mm import L2InventoryMM


def test_market_socket_loss_revokes_readiness_and_reconnect_does_not_restore_it():
    from nautilus_trader.common import SocketState
    cancelled = []
    obj = SimpleNamespace(_symbols={'a': 'A', 'b': 'B'},
        ready_status={'a': True, 'b': True}, _snapshot_seen={'a', 'b'},
        _ready_batch={'a'}, _subscription_queue=['b'], execution_enabled=False)
    obj.cancel_order = cancelled.append
    event = SimpleNamespace(endpoint='binance-futures-market-streams', state=SocketState.DISCONNECTED)
    L2InventoryMM.on_socket_state(obj, event)
    assert obj.ready_status == {'a': False, 'b': False}
    assert not obj._snapshot_seen
    event.state = SocketState.CONNECTED
    L2InventoryMM.on_socket_state(obj, event)
    assert obj.ready_status == {'a': False, 'b': False}


def test_additional_market_socket_loss_revokes_readiness():
    from nautilus_trader.common import SocketState
    obj = SimpleNamespace(_symbols={'a': 'A'}, ready_status={'a': True},
        _snapshot_seen={'a'}, _ready_batch=set(), _subscription_queue=[], execution_enabled=False)
    L2InventoryMM.on_socket_state(obj, SimpleNamespace(
        endpoint='binance-futures-market-streams-1', state=SocketState.DISCONNECTED))
    assert not obj.ready_status['a']


def test_startup_static_subscriptions_are_batched_three_and_quote_is_ready_gated():
    calls = []
    ids = tuple(f'I{i}' for i in range(7))
    obj = SimpleNamespace(
        instrument_ids=ids, _symbols={iid: iid for iid in ids}, _subscribed=set(),
        _subscriptions_started=False, ready_status={iid: False for iid in ids},
        _subscription_queue=None, _inflight_batch=(), _ready_batch=set(),
        batch_size=3,
        require_quote_service=lambda: SimpleNamespace(bind=lambda strategy: None),
        controller=None, runtime_io=None, clock=SimpleNamespace(set_timer=lambda **_: None),
        subscribe_socket_state=lambda: calls.append(('socket', None)),
        subscribe_instrument_status=lambda iid: calls.append(('status', iid)),
        subscribe_quotes=lambda iid: calls.append(('quote', iid)),
        subscribe_trades=lambda iid: calls.append(('trade', iid)),
        subscribe_book_deltas=lambda iid, *a, **k: calls.append(('book', iid)),
        subscribe_book_at_interval=lambda iid, *a, **k: calls.append(('interval', iid)),
    )
    obj._start_next_subscription_batch = lambda: L2InventoryMM._start_next_subscription_batch(obj)
    L2InventoryMM.on_start(obj)
    assert calls[0] == ('socket', None)
    assert len({iid for kind, iid in calls if kind != 'socket'}) == 3
    assert len(obj._inflight_batch) == 3

    from nautilus_trader.model import InstrumentId, Price, Quantity, QuoteTick
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    obj._symbols = {iid: 'BTCUSDT'}
    obj.ready_status = {iid: False}
    obj.last_observed = {}
    quote_calls, decisions = [], []
    obj.require_quote_service = lambda: SimpleNamespace(observe_quote=quote_calls.append)
    obj._decide_quote = lambda *args: decisions.append(args)
    quote = QuoteTick(iid, Price.from_str('99'), Price.from_str('101'),
                      Quantity.from_str('1'), Quantity.from_str('1'), 1, 1)
    L2InventoryMM.on_quote(obj, quote)
    assert quote_calls == []
    assert obj.last_observed == {}
    assert decisions == []


def test_batch_subscribes_native_book_callbacks():
    calls = []
    obj = SimpleNamespace(_inflight_batch=(), _subscription_queue=['iid'], batch_size=3,
        _subscribed=set(), subscribe_instrument_status=lambda iid: None,
        subscribe_quotes=lambda iid: None, subscribe_trades=lambda iid: None,
        subscribe_book_deltas=lambda *a, **k: None,
        subscribe_book_at_interval=lambda *a, **k: calls.append((a, k)))
    L2InventoryMM._start_next_subscription_batch(obj)
    assert calls and calls[0][0][0] == 'iid'


def test_snapshot_flag_on_first_delta_is_observed():
    obj = SimpleNamespace(_symbols={'iid': 'TEST'}, ready_status={'iid': True}, last_observed={}, _snapshot_seen=set())
    deltas = SimpleNamespace(instrument_id='iid', ts_event=10, flags=128,
                             deltas=[SimpleNamespace(flags=32), SimpleNamespace(flags=128)])
    L2InventoryMM.on_book_deltas(obj, deltas)
    assert obj._snapshot_seen == {'iid'}


def test_ready_membership_on_quote_enters_service():
    from strategies.l2_inventory_mm import QuotePlan
    calls = []
    iid = 'A'
    obj = SimpleNamespace(
        _symbols={iid: 'A'}, ready_status={iid: True}, last_observed={},
        runtime_io=None, require_quote_service=lambda: SimpleNamespace(observe_quote=lambda q: calls.append(q)),
        controller=None, _decide_quote=lambda iid, ts: calls.append((iid, ts)),
    )
    quote = SimpleNamespace(instrument_id=iid, ts_event=1)
    L2InventoryMM.on_quote(obj, quote)
    assert calls == [quote, (iid, 1)]


def test_quote_warmup_is_observed_not_callback_failure():
    from strategies.netting_service import PendingMarketData
    def pending(_):
        raise PendingMarketData('NATIVE_SIGMA_WARMUP')
    obj = SimpleNamespace(_symbols={'iid': 'TEST'}, ready_status={'iid': True}, last_observed={}, require_quote_service=lambda: SimpleNamespace(observe_quote=pending))
    quote = SimpleNamespace(instrument_id='iid', ts_event=10)
    L2InventoryMM.on_quote(obj, quote)
    assert obj.last_observed[('iid', 'quote')] == 10
    assert obj.last_readiness_reason == 'NATIVE_SIGMA_WARMUP'


def test_genuine_quote_error_is_not_swallowed():
    def broken(_):
        raise ValueError('invalid native quote')
    obj = SimpleNamespace(_symbols={'iid': 'TEST'}, ready_status={'iid': True}, last_observed={},
        require_quote_service=lambda: SimpleNamespace(observe_quote=broken))
    with pytest.raises(ValueError, match='invalid native quote'):
        L2InventoryMM.on_quote(obj, SimpleNamespace(instrument_id='iid', ts_event=10))


def test_accepted_and_fill_forward_exact_events_to_existing_service_methods():
    calls = []
    service = SimpleNamespace(observe_accepted=lambda e: calls.append(('accepted', e)),
                              observe_fill=lambda e: calls.append(('fill', e)))
    obj = SimpleNamespace(require_quote_service=lambda: service)
    accepted, fill = object(), object()
    L2InventoryMM.on_order_accepted(obj, accepted)
    L2InventoryMM.on_order_filled(obj, fill)
    assert calls == [('accepted', accepted), ('fill', fill)]


def test_static_readiness_blocks_planning_before_cache_access():
    calls = []
    obj = SimpleNamespace(_symbols={'iid': 'TEST'}, ready_status={'iid': False}, last_observed={},
        require_quote_service=lambda: object(),
        controller=SimpleNamespace(progress=lambda: calls.append('progress'),
            ready=lambda symbol: calls.append(symbol) or False))
    L2InventoryMM._decide_quote(obj, 'iid', 100)
    assert calls == []
    assert obj.readiness_reasons['iid'] == 'STATIC_BATCH_WARMING'


def test_checkpoint_blocks_dispatch_even_for_previously_built_plan():
    from strategies.l2_inventory_mm import QuotePlan
    obj = SimpleNamespace(execution_enabled=True, _symbols={'iid': 'TEST'}, ready_status={'iid': False},
        validate_plan=lambda *_: None,
        controller=SimpleNamespace(ready=lambda _: False))
    with pytest.raises(RuntimeError, match='static readiness not ready'):
        L2InventoryMM.execute_plan(obj, QuotePlan(()),
            SimpleNamespace(instrument=SimpleNamespace(id='iid')))


def test_l2_requests_account_scoped_raw_netting_inventory():
    from decimal import Decimal
    from strategies.l2_inventory_mm import QuotePlan
    requests, queries = [], []
    account = 'explicit-service-account'
    def position(iid, *, account_id):
        queries.append((iid, account_id))
        return Decimal('-0.125')
    service = SimpleNamespace(account_id=account, quote=lambda r: requests.append(r) or QuotePlan(()))
    obj = SimpleNamespace(_symbols={'iid': 'TEST'}, ready_status={'iid': True}, last_observed={}, strategy_id='strategy',
        execution_enabled=False, require_quote_service=lambda: service,
        controller=SimpleNamespace(ready=lambda _: True),
        runtime_universe=SimpleNamespace(admitted=lambda _: True),
        portfolio=SimpleNamespace(net_position=position),
        cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(),
            order_book_snapshot=lambda _, depth=100: dict(
                bids=[('99', '1')][:depth], asks=[('101', '1')][:depth],
                best_bid='99', best_ask='101', midpoint='100', ts_last=100, update_count=2),
            instrument=lambda _: object(),
            orders_open=lambda **_: (), orders_inflight=lambda **_: ()),
        validate_plan=lambda *_: None)
    L2InventoryMM._decide_quote(obj, 'iid', 100)
    assert queries == [('iid', account)]
    assert requests[0].net_position == Decimal('-0.125')


def test_native_strategy_static_membership_subscribes_configured_instruments():
    import lattice_py
    from nautilus_trader.model import InstrumentId
    calls = []
    class Strategy(L2InventoryMM):
        def subscribe_instrument_status(self, iid): calls.append(('status+', iid))
        def unsubscribe_instrument_status(self, iid): calls.append(('status-', iid))
        def subscribe_quotes(self, iid): calls.append(('quotes+', iid))
        def subscribe_trades(self, iid): calls.append(('trades+', iid))
        def subscribe_book_deltas(self, iid, *args, **kw): calls.append(('book+', iid))
        def subscribe_book_at_interval(self, iid, *args, **kw): calls.append(('interval+', iid))
        def unsubscribe_quotes(self, iid): calls.append(('quotes-', iid))
        def unsubscribe_trades(self, iid): calls.append(('trades-', iid))
        def unsubscribe_book_deltas(self, iid): calls.append(('book-', iid))
    owner = lattice_py.RuntimeUniverse(['A', 'B'])
    strategy = Strategy(['A-PERP.BINANCE'], owner, None)
    service = SimpleNamespace(account_id=None, quote=lambda _: None,
        observe_quote=lambda _: None, observe_trade=lambda _: None,
        observe_accepted=lambda _: None, observe_fill=lambda _: None,
        sync_membership=lambda ids: None)
    strategy.native_quote_owner = service
    b = InstrumentId.from_str('B-PERP.BINANCE')
    a = strategy.instrument_ids[0]
    strategy._subscription_queue = list(strategy.instrument_ids)
    strategy._start_next_subscription_batch()
    strategy._start_next_subscription_batch()
    assert not hasattr(strategy, 'sync_membership')
    assert calls == [(kind, a) for kind in ('status+', 'quotes+', 'trades+', 'book+', 'interval+')]
    assert strategy.instrument_ids == (a,)
    assert b not in strategy._subscribed


def test_observability_runs_once_after_service_on_quote_warmup():
    from strategies.netting_service import PendingMarketData
    calls = []
    def warmup(_):
        calls.append('quote')
        raise PendingMarketData('WARMING')
    service = SimpleNamespace(observe_accepted=lambda e: calls.append('service-a'),
        observe_fill=lambda e: calls.append('service-f'), observe_quote=warmup)
    obj = SimpleNamespace(require_quote_service=lambda: service,
        observability=SimpleNamespace(observe_accepted=lambda e: calls.append('status-a'),
            observe_fill=lambda e: calls.append('status-f'), observe_readiness=lambda *a: None),
        runtime_io=SimpleNamespace(pump=lambda: calls.append('pump')),
        _symbols={'iid': 'A'}, ready_status={'iid': True}, last_observed={})
    L2InventoryMM.on_order_accepted(obj, object())
    L2InventoryMM.on_order_filled(obj, object())
    L2InventoryMM.on_quote(obj, SimpleNamespace(instrument_id='iid', ts_event=7))
    assert calls == ['service-a', 'status-a', 'service-f', 'status-f', 'quote']
    assert obj.last_readiness_reason == 'WARMING'


def test_registered_strategy_has_native_strategy_id_not_id():
    import lattice_py
    from nautilus_trader.model import InstrumentId
    from strategies.l2_inventory_mm import L2InventoryMM
    universe = lattice_py.RuntimeUniverse(['XAUUSDT'])
    strategy = L2InventoryMM(['XAUUSDT-PERP.BINANCE'], universe, None)
    assert str(strategy.strategy_id) == 'LATTICE-ORDER-001'
    assert not hasattr(strategy, 'id')


def test_readiness_loss_cancels_only_account_strategy_owned_makers():
    calls = []
    def order(key, account='account', strategy='strategy', maker=True):
        return SimpleNamespace(client_order_id=key, account_id=account,
            strategy_id=strategy, is_post_only=maker)
    orders = (order('owned'), order('foreign', account='other'), order('taker', maker=False))
    obj = SimpleNamespace(cache=SimpleNamespace(orders_open=lambda **_: orders,
        orders_inflight=lambda **_: orders), strategy_id='strategy', account_id='account',
        execution_enabled=True, cancel_order=calls.append)
    L2InventoryMM._cancel_owned_makers(obj, 'iid')
    assert calls == ['owned']


def test_dispatch_rejects_changed_native_cache_cut():
    from strategies.l2_inventory_mm import QuotePlan
    obj = SimpleNamespace(cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: 8),
        clock=SimpleNamespace(timestamp_ns=lambda: 100),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'))
    plan = QuotePlan((), cache_generation=7, decision_ts_ns=100)
    assert L2InventoryMM._dispatch_cut_current(obj, plan, SimpleNamespace()) is False


def test_dispatch_rejects_expired_native_cut():
    from strategies.l2_inventory_mm import QuotePlan
    obj = SimpleNamespace(cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: 7),
        clock=SimpleNamespace(timestamp_ns=lambda: 6_000_101),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'))
    plan = QuotePlan((), cache_generation=7, decision_ts_ns=100)
    assert L2InventoryMM._dispatch_cut_current(obj, plan, SimpleNamespace()) is False


def test_dispatch_denies_changed_top_quote_even_same_economic_generation():
    from strategies.l2_inventory_mm import QuotePlan
    obj = SimpleNamespace(cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: 7,
        quote=lambda _: SimpleNamespace(ts_event=99)),
        clock=SimpleNamespace(timestamp_ns=lambda: 100),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'))
    request = SimpleNamespace(instrument=SimpleNamespace(id='iid'), quote_ts_ns=98, l2_ts_ns=98)
    assert not L2InventoryMM._dispatch_cut_current(obj,
        QuotePlan((), cache_generation=7, decision_ts_ns=100), request)


def test_epoch_tag_uses_u64_native_membership():
    obj = SimpleNamespace(_symbols={'iid': 'A'},
        runtime_universe=SimpleNamespace(member_epoch=lambda _: 17))
    assert L2InventoryMM._member_epoch(obj, 'iid') == 17
    obj.runtime_universe.member_epoch = lambda _: -1
    with pytest.raises(ValueError, match='u64'):
        L2InventoryMM._member_epoch(obj, 'iid')


@pytest.mark.parametrize('case', ['valid', 'short', 'wrong_side', 'oversize', 'non_reduce',
                                  'mixed_modify', 'pending', 'generation', 'epoch', 'version', 'permit',
                                  'checkpoint_before', 'checkpoint_during'])
def test_inactive_dispatch_submits_only_passive_reduce_only(case):
    from decimal import Decimal
    from nautilus_trader.model import OrderSide, Price, Quantity
    from strategies.l2_inventory_mm import QuotePlan, LimitIntent
    submitted = []
    state = dict(generation=7, epoch=17, version=3, permit=True, persisted=case != 'checkpoint_before')
    universe = SimpleNamespace(admitted=lambda _: False, member_epoch=lambda _: state['epoch'],
        universe_version=lambda: state['version'], member_state=lambda _: 'PAUSED',
        admitted_inactive_passive_reduce_only=lambda symbol, epoch, passive, reduce: (
            state['permit'] and symbol == 'A' and epoch == 17 and passive and reduce))
    def pin(*args, **kwargs):
        if case in ('generation', 'epoch', 'version'):
            state[case] += 1
        if case == 'permit':
            state['permit'] = False
        if case == 'checkpoint_during':
            state['persisted'] = False
        return 'pin'
    obj = SimpleNamespace(execution_enabled=True, ready_status={'iid': True},
        validate_plan=L2InventoryMM.validate_plan, _symbols={'iid': 'A'}, runtime_universe=universe,
        controller=SimpleNamespace(persistence_ready=lambda: state['persisted']),
        cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: state['generation'],
            quote=lambda _: SimpleNamespace(ts_event=90), orders_open=lambda **_: (),
            orders_inflight=lambda **_: ()), account_id='account', strategy_id='strategy',
        clock=SimpleNamespace(timestamp_ns=lambda: 100),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'),
        order_factory=SimpleNamespace(generate_client_order_id=lambda: 'id', limit=lambda **kw: kw),
        observability=SimpleNamespace(pin_dispatch=pin, observe_readiness=lambda *a: None),
        submit_order_list=submitted.append)
    request = SimpleNamespace(instrument=SimpleNamespace(id='iid'), quote_ts_ns=90, l2_ts_ns=90,
        open_orders=(), inflight_orders=(), net_position=Decimal('2'),
        book=SimpleNamespace(midpoint=lambda: 100), ts_event=100)
    if case == 'short': request.net_position = Decimal('-2')
    if case == 'pending': request.inflight_orders = (SimpleNamespace(client_order_id='pending'),)
    side = OrderSide.BUY if case in ('short', 'wrong_side') else OrderSide.SELL
    action = LimitIntent(side, Price.from_str('101'), Quantity.from_str('3' if case == 'oversize' else '1'),
                         reduce_only=case != 'non_reduce')
    actions = (action,)
    if case == 'mixed_modify':
        from strategies.l2_inventory_mm import ModifyIntent
        request.open_orders = (SimpleNamespace(client_order_id='owned'),)
        actions += (ModifyIntent('owned', Price.from_str('101'), Quantity.from_str('1')),)
    plan = QuotePlan(actions, cache_generation=7, decision_ts_ns=100)
    if case in ('wrong_side', 'oversize', 'non_reduce', 'mixed_modify', 'pending'):
        with pytest.raises(ValueError):
            L2InventoryMM.execute_plan(obj, plan, request)
    else:
        L2InventoryMM.execute_plan(obj, plan, request)
    if case in ('valid', 'short'):
        assert len(submitted) == 1
        assert submitted[0][0]['post_only'] and submitted[0][0]['reduce_only']
    else:
        assert not submitted


def test_inactive_checkpoint_barrier_blocks_decision_and_preserves_cancel():
    from strategies.l2_inventory_mm import QuotePlan, CancelIntent
    planned, cancelled = [], []
    universe = SimpleNamespace(admitted=lambda _: False, member_epoch=lambda _: 1,
        admitted_inactive_passive_reduce_only=lambda *args: True)
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={'iid': 'A'}, ready_status={'iid': True},
        controller=SimpleNamespace(persistence_ready=lambda: False), runtime_universe=universe,
        require_quote_service=lambda: SimpleNamespace(quote=planned.append),
        execution_enabled=True, account_id='a', strategy_id='s', cancel_order=cancelled.append,
        cache=SimpleNamespace(orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        validate_plan=L2InventoryMM.validate_plan)
    L2InventoryMM._decide_quote(obj, 'iid', 100)
    assert planned == []
    assert cancelled == ['owned']
    cancelled.clear()
    request = SimpleNamespace(instrument=SimpleNamespace(id='iid'), open_orders=(order,), inflight_orders=())
    L2InventoryMM.execute_plan(obj, QuotePlan((CancelIntent('owned'),)), request)
    assert cancelled == ['owned']


def test_active_controller_not_ready_blocks_decision_and_preserves_cancel():
    from strategies.l2_inventory_mm import QuotePlan, CancelIntent
    planned, cancelled = [], []
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={'iid': 'A'}, ready_status={'iid': True},
        controller=SimpleNamespace(ready=lambda symbol: False),
        runtime_universe=SimpleNamespace(admitted=lambda _: True),
        require_quote_service=lambda: SimpleNamespace(quote=planned.append),
        execution_enabled=True, account_id='a', strategy_id='s', cancel_order=cancelled.append,
        cache=SimpleNamespace(orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        validate_plan=L2InventoryMM.validate_plan)
    L2InventoryMM._decide_quote(obj, 'iid', 100)
    assert planned == []
    assert cancelled == ['owned']
    assert obj.readiness_reasons['iid'] == 'NATIVE_CHECKPOINT_NOT_READY'
    cancelled.clear()
    request = SimpleNamespace(instrument=SimpleNamespace(id='iid'), open_orders=(order,), inflight_orders=())
    L2InventoryMM.execute_plan(obj, QuotePlan((CancelIntent('owned'),)), request)
    assert cancelled == ['owned']


def test_dispatch_tags_epoch_and_submits_entire_batch_before_own_cache_change():
    from strategies.l2_inventory_mm import QuotePlan, LimitIntent
    from nautilus_trader.model import Price, Quantity, OrderSide
    generation, submitted, factory_calls = [7], [], []
    def submit(order):
        submitted.append(order)
        generation[0] += 1
    def limit(**kwargs):
        factory_calls.append(kwargs)
        return object()
    request = SimpleNamespace(instrument=SimpleNamespace(id='iid'),
        quote_ts_ns=90, l2_ts_ns=90, net_position=__import__('decimal').Decimal(0),
        book=SimpleNamespace(midpoint=lambda: 100), ts_event=100)
    obj = SimpleNamespace(execution_enabled=True, ready_status={'iid': True}, validate_plan=lambda *_: None,
        _symbols={'iid': 'A'}, runtime_universe=SimpleNamespace(admitted=lambda _: True,
            member_epoch=lambda _: 17, universe_version=lambda: 3, member_state=lambda _: "ACTIVE"),
        controller=SimpleNamespace(ready=lambda _: True),
        cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: generation[0],
            quote=lambda _: SimpleNamespace(ts_event=90)),
        clock=SimpleNamespace(timestamp_ns=lambda: 100),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'),
        order_factory=SimpleNamespace(limit=limit, generate_client_order_id=lambda: 'preallocated'),
        observability=SimpleNamespace(pin_dispatch=lambda order, *, snapshot, admission: 'test-pin'), submit_order=submit,
        submit_order_list=lambda orders: submit(orders))
    action = LimitIntent(OrderSide.BUY, Price.from_str('10'), Quantity.from_str('1'))
    L2InventoryMM.execute_plan(obj, QuotePlan((action, action),
        cache_generation=7, decision_ts_ns=100), request)
    assert len(submitted) == 1
    assert isinstance(submitted[0], list)
    assert len(submitted[0]) == 2
    assert len(factory_calls) == 2
    assert all(call['tags'] == ['lattice_member_epoch:17', 'evidence_ref:test-pin'] for call in factory_calls)


def test_static_readiness_loss_records_per_member_readiness():
    obj = SimpleNamespace(_symbols={'iid': 'A'}, ready_status={'iid': False}, last_observed={}, readiness_reasons={},
        require_quote_service=lambda: object(),
        controller=SimpleNamespace(progress=lambda: None, ready=lambda _: False))
    L2InventoryMM._decide_quote(obj, 'iid', 100)
    assert obj.readiness_reasons['iid'] == 'STATIC_BATCH_WARMING'


def test_quote_readiness_loss_withdraws_existing_makers():
    from strategies.netting_service import PendingMarketData
    def pending(_): raise PendingMarketData('NATIVE_SIGMA_WARMUP')
    cancelled = []
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={'iid': 'A'}, ready_status={'iid': True}, last_observed={},
        require_quote_service=lambda: SimpleNamespace(observe_quote=pending),
        execution_enabled=True, account_id='a', strategy_id='s',
        cache=SimpleNamespace(orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        cancel_order=cancelled.append)
    L2InventoryMM.on_quote(obj, SimpleNamespace(instrument_id='iid', ts_event=10))
    assert cancelled == ['owned']



@pytest.mark.parametrize('invalidate', ['generation', 'quote', 'l2', 'expired', 'pin_error', 'controller', None])
def test_real_factory_batch_is_atomic_under_callback_invalidation(invalidate):
    from nautilus_trader.common import Clock, OrderFactory
    from nautilus_trader.model import InstrumentId, TraderId, StrategyId, OrderSide, Price, Quantity
    from strategies.l2_inventory_mm import QuotePlan, LimitIntent
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    factory = OrderFactory(TraderId.from_str('TEST-001'), StrategyId.from_str('MM-001'), Clock.new_test())
    state = dict(generation=7, quote=90, now=100, ready=True)
    submitted, pinned = [], []
    observed = {(iid, 'l2'): 90}
    def pin(order, *, snapshot, admission):
        assert snapshot['q'] == '0.1'
        assert snapshot['cache_generation'] == 7
        assert snapshot['decision_ts_ns'] == 100
        assert len(snapshot['plan']) == 6
        assert admission == dict(runtime_universe_version=3, member_epoch=17,
            member_state='ACTIVE', admitted=True, cache_generation=7, decision_ts_ns=100)
        pinned.append(order)
        if invalidate == 'generation': state['generation'] += 1
        if invalidate == 'quote': state['quote'] += 1
        if invalidate == 'l2': observed[(iid, 'l2')] += 1
        if invalidate == 'expired': state['now'] = 6_000_101
        if invalidate == 'pin_error': raise RuntimeError('pin failed')
        if invalidate == 'controller': state['ready'] = False
        return 'test-pin'
    obj = SimpleNamespace(execution_enabled=True, ready_status={iid: True}, validate_plan=L2InventoryMM.validate_plan,
        _symbols={iid: 'BTCUSDT'}, last_observed=observed,
        controller=SimpleNamespace(ready=lambda _: state['ready']),
        runtime_universe=SimpleNamespace(admitted=lambda _: True, member_epoch=lambda _: 17, universe_version=lambda: 3, member_state=lambda _: "ACTIVE"),
        cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: state['generation'],
            quote=lambda _: SimpleNamespace(ts_event=state['quote'])),
        clock=SimpleNamespace(timestamp_ns=lambda: state['now']),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'),
        order_factory=factory, submit_order_list=submitted.append,
        observability=SimpleNamespace(pin_dispatch=pin))
    request = SimpleNamespace(instrument=SimpleNamespace(id=iid), quote_ts_ns=90, l2_ts_ns=90,
        open_orders=(), inflight_orders=(), net_position=__import__('decimal').Decimal('0.1'),
        book=SimpleNamespace(midpoint=lambda: 100), ts_event=100)
    actions = tuple(LimitIntent(side, Price.from_str(str(price)), Quantity.from_str('0.001'))
        for side in (OrderSide.BUY, OrderSide.SELL) for price in (99, 100, 101))
    plan = QuotePlan(actions, cache_generation=7, decision_ts_ns=100)
    if invalidate == 'pin_error':
        with pytest.raises(RuntimeError, match='pin failed'):
            L2InventoryMM.execute_plan(obj, plan, request)
    else:
        L2InventoryMM.execute_plan(obj, plan, request)
    if invalidate is not None:
        assert submitted == []
    else:
        assert len(submitted) == 1 and len(submitted[0]) == 6
        assert [o.client_order_id for o in pinned] == [o.client_order_id for o in submitted[0]]
        assert len({str(order.client_order_id) for order in pinned}) == 6
        assert all(order.tags == ['lattice_member_epoch:17', 'evidence_ref:test-pin'] for order in submitted[0])
        assert all(order.linked_order_ids is None for order in submitted[0])
        assert all(order.is_post_only and not order.is_reduce_only for order in submitted[0])


def test_mixed_plan_cancels_all_without_submitting_entries():
    from strategies.l2_inventory_mm import QuotePlan, CancelIntent, LimitIntent
    from nautilus_trader.model import OrderSide, Price, Quantity
    cancelled = []
    obj = SimpleNamespace(execution_enabled=True, ready_status={'iid': True}, validate_plan=lambda *_: None,
        _symbols={'iid': 'A'}, runtime_universe=SimpleNamespace(admitted=lambda _: True),
        cancel_order=cancelled.append)
    entry = LimitIntent(OrderSide.BUY, Price.from_str('10'), Quantity.from_str('1'))
    L2InventoryMM.execute_plan(obj, QuotePlan((entry, CancelIntent('one'), entry, CancelIntent('two'))),
        SimpleNamespace(instrument=SimpleNamespace(id='iid')))
    assert cancelled == ['one', 'two']



def test_original_native_submit_order_list_denies_whole_list_on_notional_limit():
    from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
    from nautilus_trader.trading import Strategy
    from nautilus_trader.model import (InstrumentId, Symbol, Currency, CryptoPerpetual,
        Price, Quantity, Money, Venue, OmsType, AccountType, OrderSide)
    engine = BacktestEngine(BacktestEngineConfig(bypass_logging=True))
    try:
        iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
        engine.add_venue(Venue('BINANCE'), OmsType.NETTING, AccountType.MARGIN,
                         [Money.from_str('10000 USDT')])
        instrument = CryptoPerpetual(iid, Symbol('BTCUSDT'), Currency.from_str('BTC'),
            Currency.from_str('USDT'), Currency.from_str('USDT'), False,
            2, 3, Price.from_str('0.01'), Quantity.from_str('0.001'), 0, 0,
            min_quantity=Quantity.from_str('0.001'), max_quantity=Quantity.from_str('1000.000'),
            min_notional=Money.from_str('0.01 USDT'), max_notional=Money.from_str('1 USDT'))
        engine.add_instrument(instrument)
        from nautilus_trader.model import QuoteTick
        class NativeBatchStrategy(Strategy):
            def on_start(self):
                orders = [self.order_factory.limit(iid, OrderSide.BUY, Quantity.from_str('0.020'),
                            Price.from_str('100.00'), post_only=True) for _ in range(6)]
                Strategy.submit_order_list(self, orders)
        strategy = NativeBatchStrategy()
        engine.add_strategy(strategy)
        engine.add_data([QuoteTick(iid, Price.from_str('99.00'), Price.from_str('101.00'),
                                  Quantity.from_str('1.000'), Quantity.from_str('1.000'), 1, 1)])
        engine.run()
        cached = engine.cache.orders()
        assert len(cached) == 6
        assert all(str(order.status) == 'DENIED' for order in cached)
        assert len({str(order.order_list_id) for order in cached}) == 1
        assert all(order.order_list_id is not None for order in cached)
        assert all(order.linked_order_ids is None for order in cached)
    finally:
        engine.dispose()


def test_readiness_observer_only_receives_changes():
    calls = []
    obj = SimpleNamespace(observability=SimpleNamespace(observe_readiness=lambda *a: calls.append(a)))
    for reason in ('WARMING', 'WARMING', 'READY', 'READY'):
        L2InventoryMM._record_readiness(obj, 'iid', reason)
    assert calls == [('iid', 'WARMING'), ('iid', 'READY')]


def test_dispatch_real_observer_writer_binds_initial_native_order_tags(tmp_path):
    import json
    from decimal import Decimal
    from nautilus_trader.common import Clock, OrderFactory, Cache
    from nautilus_trader.model import InstrumentId, TraderId, StrategyId, OrderSide, Price, Quantity
    from strategies.l2_inventory_mm import QuotePlan, LimitIntent
    from strategies.observability import Observability, create_event_sink
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    factory = OrderFactory(TraderId.from_str('TEST-001'), StrategyId.from_str('MM-001'), Clock.new_test())
    path = tmp_path / 'dispatch.jsonl'
    sink = create_event_sink(path, capacity=16)
    observer = Observability(instrument_ids=(iid,), cache=Cache(), service=None, controller=None, sink=sink)
    submitted = []
    obj = SimpleNamespace(execution_enabled=True, ready_status={iid: True}, validate_plan=L2InventoryMM.validate_plan,
        _symbols={iid: 'BTCUSDT'},
        controller=SimpleNamespace(ready=lambda _: True),
        runtime_universe=SimpleNamespace(admitted=lambda _: True, member_epoch=lambda _: 17,
            universe_version=lambda: 3, member_state=lambda _: 'ACTIVE'),
        cache=SimpleNamespace(instrument_status=lambda _: native_trading_status(), state_generation=lambda: 7, quote=lambda _: SimpleNamespace(ts_event=90)),
        clock=SimpleNamespace(timestamp_ns=lambda: 100),
        require_quote_service=lambda: SimpleNamespace(max_age_ms=5, account_id='account'),
        order_factory=factory, submit_order_list=submitted.append, observability=observer)
    request = SimpleNamespace(instrument=SimpleNamespace(id=iid), quote_ts_ns=90, l2_ts_ns=90,
        open_orders=(), inflight_orders=(), net_position=Decimal('0.1'),
        book=SimpleNamespace(midpoint=lambda: 100), ts_event=100)
    action = LimitIntent(OrderSide.BUY, Price.from_str('99'), Quantity.from_str('0.001'))
    sink.start()
    try:
        L2InventoryMM.execute_plan(obj, QuotePlan((action,), cache_generation=7, decision_ts_ns=100), request)
    finally:
        assert sink.stop(timeout=2)
    assert len(submitted) == 1
    order = submitted[0][0]
    assert len(order.tags) == 2 and order.tags[1].startswith('evidence_ref:')
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 1
    assert str(order.client_order_id) in json.dumps(rows)
    assert 'command_consumed_inputs' in json.dumps(rows)
    assert sink.snapshot()['written'] == 1
    obj.observability = None
    with pytest.raises(RuntimeError, match='observer required'):
        L2InventoryMM.execute_plan(obj, QuotePlan((action,), cache_generation=7, decision_ts_ns=100), request)
    assert len(submitted) == 1


@pytest.fixture
def native_status_cache():
    from nautilus_trader.backtest import BacktestEngine, BacktestEngineConfig
    from nautilus_trader.model import (InstrumentId, Symbol, Currency, CryptoPerpetual,
        Price, Quantity)
    engine = BacktestEngine(BacktestEngineConfig(bypass_logging=True))
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    from nautilus_trader.model import Venue, OmsType, AccountType, Money
    engine.add_venue(Venue('BINANCE'), OmsType.NETTING, AccountType.MARGIN,
                     [Money.from_str('10000 USDT')])
    engine.add_instrument(CryptoPerpetual(iid, Symbol('BTCUSDT'), Currency.from_str('BTC'),
        Currency.from_str('USDT'), Currency.from_str('USDT'), False,
        2, 3, Price.from_str('0.01'), Quantity.from_str('0.001'), 0, 0))
    yield engine, iid
    engine.dispose()


def test_missing_native_status_blocks_planning_and_withdraws_makers(native_status_cache):
    engine, iid = native_status_cache
    cancelled, planned = [], []
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={iid: 'BTCUSDT'}, ready_status={iid: True}, last_observed={},
        require_quote_service=lambda: SimpleNamespace(quote=planned.append),
        controller=SimpleNamespace(ready=lambda _: True),
        runtime_universe=SimpleNamespace(admitted=lambda _: True),
        cache=SimpleNamespace(instrument_status=engine.cache.instrument_status,
            orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        account_id='a', strategy_id='s', execution_enabled=True, cancel_order=cancelled.append)
    L2InventoryMM._decide_quote(obj, iid, 100)
    assert planned == []
    assert cancelled == ['owned']
    assert obj.readiness_reasons[iid] == 'NT_INSTRUMENT_STATUS_PENDING'


@pytest.mark.parametrize('trading', [None, False, True])
def test_native_status_callback_uses_engine_cache_not_callback_mirror(native_status_cache, trading):
    from nautilus_trader.model import InstrumentStatus, MarketStatusAction
    from nautilus_trader.trading import Strategy
    engine, iid = native_status_cache
    cancelled, observed = [], []
    class StatusStrategy(Strategy):
        def on_start(self): self.subscribe_instrument_status(iid)
        def on_instrument_status(self, event):
            assert self.cache.instrument_status(iid) == event
            observed.append(event)
            L2InventoryMM.on_instrument_status(obj, event)
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={iid: 'BTCUSDT'}, ready_status={iid: True}, last_observed={},
        cache=SimpleNamespace(instrument_status=engine.cache.instrument_status,
            orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        account_id='a', strategy_id='s', execution_enabled=True, cancel_order=cancelled.append)
    event = InstrumentStatus(iid, MarketStatusAction.TRADING, 1, 1, is_trading=trading)
    engine.add_strategy(StatusStrategy())
    engine.add_data([event])
    engine.run()
    assert observed == [event]
    assert cancelled == ([] if trading is True else ['owned'])
    assert obj.last_observed[(iid, 'instrument_status')] == 1


def native_trading_status():
    from nautilus_trader.model import InstrumentId, InstrumentStatus, MarketStatusAction
    return InstrumentStatus(InstrumentId.from_str('BTCUSDT-PERP.BINANCE'),
        MarketStatusAction.TRADING, 1, 1, is_trading=True)


def test_status_state_persists_and_callback_cannot_override_native_cache(native_status_cache):
    from nautilus_trader.model import InstrumentStatus, MarketStatusAction
    engine, iid = native_status_cache
    event = InstrumentStatus(iid, MarketStatusAction.TRADING, 1, 1, is_trading=True)
    engine.add_data([event])
    engine.run()
    obj = SimpleNamespace(_symbols={iid: 'BTCUSDT'}, ready_status={iid: True}, last_observed={}, cache=engine.cache,
        execution_enabled=False, clock=SimpleNamespace(timestamp_ns=lambda: 10**18))
    assert L2InventoryMM._trading_status_ready(obj, iid)
    # A direct old callback is only observed; the latest native cache is truth.
    L2InventoryMM.on_instrument_status(obj,
        InstrumentStatus(iid, MarketStatusAction.HALT, 0, 0, is_trading=False))
    assert L2InventoryMM._trading_status_ready(obj, iid)
    assert not hasattr(obj, 'instrument_statuses')


def test_dispatch_missing_native_status_withdraws_before_factory(native_status_cache):
    from strategies.l2_inventory_mm import QuotePlan, LimitIntent
    from nautilus_trader.model import OrderSide, Price, Quantity
    engine, iid = native_status_cache
    cancelled, submitted = [], []
    order = SimpleNamespace(client_order_id='owned', account_id='a', strategy_id='s', is_post_only=True)
    obj = SimpleNamespace(_symbols={iid: 'BTCUSDT'}, ready_status={iid: True}, execution_enabled=True,
        validate_plan=lambda *_: None, account_id='a', strategy_id='s',
        controller=SimpleNamespace(ready=lambda _: True),
        runtime_universe=SimpleNamespace(admitted=lambda _: True),
        cache=SimpleNamespace(instrument_status=engine.cache.instrument_status,
            orders_open=lambda **_: (order,), orders_inflight=lambda **_: ()),
        cancel_order=cancelled.append, submit_order_list=submitted.append)
    action = LimitIntent(OrderSide.BUY, Price.from_str('100'), Quantity.from_str('1'))
    L2InventoryMM.execute_plan(obj, QuotePlan((action,)),
        SimpleNamespace(instrument=SimpleNamespace(id=iid)))
    assert cancelled == ['owned']
    assert submitted == []
    assert obj.readiness_reasons[iid] == 'NT_INSTRUMENT_STATUS_PENDING'
