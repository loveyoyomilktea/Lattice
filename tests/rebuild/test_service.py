"""Caller evidence only: economics use explicit doubles, NOT loaded native proof.

Real NT instruments/books/types feed the real QuoteRequest->QuotePlan caller.
The Cache/Portfolio below are read-only fixture projections, not live NT proof.
"""
from decimal import Decimal as D, getcontext, localcontext, ROUND_UP
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nautilus_trader.model import (
    AccountId, BookOrder, BookType, ClientOrderId, CryptoPerpetual, Currency,
    InstrumentId, MarkPriceUpdate, Money, OrderBook, OrderSide, Price, Quantity, StrategyId, Symbol,
)
from strategies.l2_inventory_mm import QuoteRequest, QuotePlan, LimitIntent, CancelIntent, L2InventoryMM


class NativeDouble:
    """Records native-owner calls; numbers here prove orchestration only."""
    def __init__(self):
        self.calls = []
        self.sigma = '0.1'
        self.upper = '1'
        self.gross = '31'
        self.net = '28'
        owner = self
        class Model:
            def __init__(self, iid, *, membership_epoch, num_levels=3):
                owner.calls.append(('model', iid))
                owner.calls.append(('model_epoch', membership_epoch))
                owner.calls.append(('model_levels', num_levels))
                self.num_levels = num_levels
            def observe_price(self, mid, now):
                owner.calls.append(('observe_price', mid, now))
            def quote(self, mid, q, bids, asks, now, *, capital_allocation=None, mark_price=None, sim_circuit_level=None, observe_features=True):
                owner.calls.append(('quote', mid, q, bids, asks, now))
                owner.calls.append(('target_inputs', capital_allocation, mark_price))
                return dict(status='READY', volatility=owner.sigma, volatility_quality='VALID', as_of_ms=now, volatility_as_of_ms=now,
                            r='100', delta_bid_abs='1', delta_ask_abs='1',
                            bid_levels=['99', '98', '97'][:self.num_levels],
                            ask_levels=['101', '102', '103'][:self.num_levels], toxic=False,
                            target_quality='VALID' if capital_allocation is not None else 'PENDING', mark_price=mark_price,
                            q_eff='0.125', z_obi='0.2', z_ofi='-0.3', predicted_direction='1', size_boost='0', vpin_scale='1', vpin_strong_pause=False, vpin_all_cancel=False)
            def trade(self, *args):
                owner.calls.append(('trade', args))
        self.NettingModel = Model
    def netting_allocations(self, capital, sigmas):
        self.calls.append(('allocations', capital, sigmas))
        return ['500'] * len(sigmas)
    def netting_quantity(self, **kwargs):
        self.calls.append(('quantity', kwargs))
        return dict(buy_levels=[dict(price=p, quantity='0.010') for p in kwargs['prices_bid']],
                    sell_levels=[dict(price=p, quantity='0.010') for p in kwargs['prices_ask']])
    def netting_portfolio_risk(self, **kwargs):
        self.calls.append(('risk', kwargs))
        admitted = (D(self.upper) <= D(kwargs['equity']) * D(kwargs['risk_fraction'])
                    and D(self.gross) <= D(kwargs['equity']) * D(kwargs['gross_fraction'])
                    and D(self.gross) <= D(kwargs['equity']) * D(kwargs['delta_fraction'])
                    and D(self.net) <= D(kwargs['equity']) * D(kwargs['net_fraction']))
        return dict(admitted=admitted, pending_volatility_upper_bound=self.upper,
                    gross_exposure_upper_bound=self.gross,
                    net_exposure_upper_bound=self.net)
    def netting_check_order(self, *args):
        self.calls.append(('check', args))
        return True


@pytest.fixture
def setup():
    from strategies.netting_service import NettingService
    ids = tuple(InstrumentId.from_str(f'C{i}USDT-PERP.BINANCE') for i in range(20))
    instruments, books = {}, {}
    for iid in ids:
        instruments[iid] = CryptoPerpetual(iid, Symbol.from_str(str(iid).split('-')[0]),
            Currency.from_str('BTC'), Currency.from_str('USDT'), Currency.from_str('USDT'),
            False, 2, 3, Price.from_str('0.01'), Quantity.from_str('0.001'), 0, 0,
            min_quantity=Quantity.from_str('0.001'), max_quantity=Quantity.from_str('1000.000'),
            min_notional=Money.from_str('0.5 USDT'), max_notional=Money.from_str('100000 USDT'),
            min_price=Price.from_str('0.01'), max_price=Price.from_str('100000.00'),
            margin_init=D('.1'))
        book = books[iid] = OrderBook(iid, BookType.L2_MBP)
        for side, price, oid in ((OrderSide.BUY, '99.00', 1), (OrderSide.SELL, '101.00', 2)):
            book.add(BookOrder(side, Price.from_str(price), Quantity.from_str('1'), oid), 0, 0, 0)
    account = AccountId.from_str('BINANCE-001')
    universe = NS(member_epoch=lambda symbol: 1, admitted=lambda symbol: True)
    orders, inflight, positions = [], [], []
    def order_book_snapshot(iid, depth=100):
        book = books.get(iid)
        if book is None:
            return None
        return dict(
            bids=[(str(level.price), str(level.size())) for level in book.bids(depth)],
            asks=[(str(level.price), str(level.size())) for level in book.asks(depth)],
            best_bid=str(book.best_bid_price()) if book.best_bid_price() is not None else None,
            best_ask=str(book.best_ask_price()) if book.best_ask_price() is not None else None,
            midpoint=str(book.midpoint()) if book.midpoint() is not None else None,
            ts_last=book.ts_last, update_count=book.update_count,
        )
    cache = NS(owner_token='fixture-cache', instrument=instruments.get,
               order_book_snapshot=order_book_snapshot,
               orders_open=lambda: orders, orders_inflight=lambda: inflight,
               positions_open=lambda: positions)
    cache.shares_owner = lambda other: getattr(other, 'owner_token', None) == 'fixture-cache'
    from nautilus_trader.model import MarginAccount, AccountState, AccountType, AccountBalance
    from nautilus_trader.core import UUID4
    margin_account = MarginAccount(AccountState(account, AccountType.MARGIN,
        [AccountBalance(Money.from_str('10000 USDT'), Money.from_str('0 USDT'),
                        Money.from_str('10000 USDT'))], [], True, UUID4(), 0, 0), True)
    cache.account = lambda account_id: margin_account if account_id == account else None
    cache.state_generation = lambda: 7
    cache.quote = lambda iid: NS(ts_event=1_000_000_000)
    marks = {iid: MarkPriceUpdate(iid, Price.from_str('100.00'),
                                  1_000_000_000, 1_000_000_000) for iid in ids}
    cache.mark_price = marks.get
    portfolio = NS(owner_token='fixture-portfolio', net_position=lambda iid, *, account_id: D('0.25') if iid == ids[0] else D('0'),
                   equity=lambda **kwargs: {Currency.from_str('USDT'): Money.from_str('10000 USDT')})
    portfolio.shares_owner = lambda other: getattr(other, 'owner_token', None) == 'fixture-portfolio'
    portfolio.instrument_initial_margins = lambda *, account_id: margin_account.initial_margins()
    strategy = NS(strategy_id=StrategyId.from_str('MM-001'), instrument_ids=ids,
                  cache=cache, portfolio=portfolio, runtime_universe=universe, execution_enabled=True,
                  clock=NS(timestamp_ns=lambda: 1_000_000_000), target_reduction_instrument=None,
                  ready_status={iid: True for iid in ids})
    native = NativeDouble()
    correlation = lambda cache, ids, now: dict(rows=[['observed-native-only']],
                                             sample_count=30, timestamp_ms=now)
    service = NettingService(native, account_id=account, instrument_ids=ids,
                            runtime_universe=universe, correlation=correlation).bind(strategy)
    for iid in ids:
        service.observe_quote(NS(instrument_id=iid, ts_event=1_000_000_000,
                                 bid_price=Price.from_str('99'), ask_price=Price.from_str('101')))
    def request():
        return QuoteRequest(instruments[ids[0]], books[ids[0]], D('0.25'),
                            tuple(orders), tuple(inflight), 1_000_000_000, universe)
    return NS(service=service, native=native, strategy=strategy, request=request,
              orders=orders, inflight=inflight, positions=positions)


def test_utilization_uses_native_initial_margin_capacity(setup):
    account = setup.strategy.cache.account(setup.service.account_id)
    request = setup.request()
    plan = setup.service.quote(request)
    assert len(plan.actions) == 6
    incremental = sum((a.as_decimal() for a in (
        account.calculate_initial_margin(request.instrument, action.quantity, action.price)
        for action in plan.actions)), D(0))
    assert incremental > 0
    # Snapshot is real NT margin state, not a Python margin formula.
    account.update_initial_margin(request.instrument.id,
        Money(D('5000') - incremental, Currency.from_str('USDT')))
    assert len(setup.service.quote(request).actions) == 6
    account.update_initial_margin(request.instrument.id, Money.from_str('5000 USDT'))
    assert setup.service.quote(request).actions == ()


def test_utilization_keep_does_not_double_count_native_reserved_orders(setup):
    request = setup.request()
    plan = setup.service.quote(request)
    setup.orders.extend(order(setup, action, i) for i, action in enumerate(plan.actions))
    account = setup.strategy.cache.account(setup.service.account_id)
    account.update_initial_margin(request.instrument.id, Money.from_str('5000 USDT'))
    assert setup.service.quote(setup.request()).actions == ()
    account.update_initial_margin(request.instrument.id, Money.from_str('5000.01 USDT'))
    assert all(isinstance(a, CancelIntent) for a in setup.service.quote(setup.request()).actions)


def test_utilization_native_free_includes_maintenance_without_double_count(setup):
    account = setup.strategy.cache.account(setup.service.account_id)
    instrument = setup.request().instrument
    account.update_initial_margin(instrument.id, Money.from_str('4999 USDT'))
    account.update_maintenance_margin(instrument.id, Money.from_str('1000 USDT'))
    # Locked is 5999, but initial is only 4999: do not add the two.
    assert account.balance_locked(Currency.from_str('USDT')).as_decimal() == D('5999')
    assert len(setup.service.quote(setup.request()).actions) == 6
    account.update_maintenance_margin(instrument.id, Money.from_str('5001 USDT'))
    assert account.balance_free(Currency.from_str('USDT')).as_decimal() == 0
    assert setup.service.quote(setup.request()).actions == ()


def test_utilization_missing_owner_and_non_usdt_margin_are_pending(setup):
    from strategies.netting_service import PendingMarketData
    setup.strategy.portfolio.instrument_initial_margins = lambda **kw: None
    with pytest.raises(PendingMarketData, match='NT_INITIAL_MARGINS_UNAVAILABLE'):
        setup.service.quote(setup.request())
    setup.strategy.portfolio.instrument_initial_margins = lambda **kw: {
        setup.request().instrument.id: Money.from_str('1 BTC')}
    with pytest.raises(PendingMarketData, match='NATIVE_FX_UNAVAILABLE'):
        setup.service.quote(setup.request())


def test_service_missing_correlation_is_named_and_fail_closed(setup):
    from strategies.netting_service import PendingMarketData
    setup.service.correlation = None
    with pytest.raises(PendingMarketData, match='MMRS_CORRELATION_UNAVAILABLE'):
        setup.service.quote(setup.request())


def test_real_quote_plan_uses_native_owners_shared_q_and_native_nt_types(setup):
    plan = setup.service.quote(setup.request())
    assert isinstance(plan, QuotePlan)
    assert len(plan.actions) == 6
    assert all(isinstance(a, LimitIntent) for a in plan.actions)
    assert [str(a.price) for a in plan.actions] == ['99.00', '98.00', '97.00', '101.00', '102.00', '103.00']
    L2InventoryMM.validate_plan(plan, setup.request())
    calls = setup.native.calls
    quantity = next(c[1] for c in calls if c[0] == 'quantity')
    assert quantity['q'] == '0.25'
    assert quantity['occupied'] == '25.000'
    assert quantity['allocation'] == '500'
    assert len(next(c[2] for c in calls if c[0] == 'allocations')) == 20
    assert all(c[1][3] == '0.25' for c in calls if c[0] == 'check')
    risk = next(c[1] for c in calls if c[0] == 'risk')
    assert risk['positions'][0] == '25.000'
    assert risk['rows'] == [['observed-native-only']]
    assert D(risk['buy_pending'][0]) > 0 and D(risk['sell_pending'][0]) > 0


def test_explicit_equal_policy_reserves_unready_shares_and_uses_real_volatility(setup):
    ids = setup.service.instrument_ids
    setup.service.allocation_policy = 'equal'
    setup.strategy.ready_status = {ids[0]: True, ids[1]: True}
    setup.service._observations[ids[1]]['volatility'] = '0.3'
    setup.native.netting_allocations = lambda *_: pytest.fail('inverse allocation called')
    setup.service.quote(setup.request())
    risk = next(c[1] for c in setup.native.calls if c[0] == 'risk')
    assert list(map(D, risk['allocations'])) == [D('500'), D('500')]
    assert risk['vols'] == ['0.1', '0.3']


def test_equal_allocation_one_thirtieth_fits_native_decimal_without_overspending(setup):
    setup.service.instrument_ids = tuple(range(30))
    allocation = setup.service._equal_allocation(D('1'))
    assert allocation == D('0.0333333333333333333333333333')
    assert allocation.as_tuple().exponent >= -28
    assert int(''.join(map(str, allocation.as_tuple().digits))) <= (1 << 96) - 1
    assert allocation * 30 <= D('1')


@pytest.mark.parametrize('equity,count,expected', [
    ('1', 3, '0.3333333333333333333333333333'),
    ('0.0000000000000000000000000001', 2, '0'),
    ('79228162514264337593543950335', 1, '79228162514264337593543950335'),
    ('79228162514264337593543950335', 2, '39614081257132168796771975167'),
])
def test_equal_allocation_native_boundaries_and_context(setup, equity, count, expected):
    setup.service.instrument_ids = tuple(range(count))
    with localcontext() as context:
        context.prec = 3
        context.rounding = ROUND_UP
        context.clear_flags()
        before = context.copy()
        result = setup.service._equal_allocation(D(equity))
        assert result == D(expected)
        assert getcontext().prec == before.prec
        assert getcontext().rounding == before.rounding
        assert getcontext().flags == before.flags
    with localcontext() as context:
        context.prec = 100
        assert result * count <= D(equity)
        assert result.as_tuple().exponent >= -28
        assert int(''.join(map(str, result.as_tuple().digits))) <= (1 << 96) - 1


def test_equal_allocation_exceeds_native_range_fails_closed(setup):
    setup.service.instrument_ids = (0,)
    with pytest.raises(ValueError, match='native decimal range'):
        setup.service._equal_allocation(D('79228162514264337593543950336'))


def test_equal_allocation_is_accepted_by_loaded_native_quantity(setup):
    import lattice_py
    setup.service.instrument_ids = tuple(range(30))
    allocation = str(setup.service._equal_allocation(D('1')))
    result = lattice_py.netting_quantity(
        q='0', mid='100', allocation=allocation, occupied='0', q_eff='0',
        raw_z_obi='0', raw_z_ofi='0', predicted_direction='0', size_boost='1',
        vpin_scale='1', strong_pause=False, all_cancel=False, min_notional='5',
        baseline=['20'] * 3, prices_bid=['100'] * 3, prices_ask=['100'] * 3,
        weights=['1'] * 3, step='0.01', min_quantity='0.01')
    assert isinstance(result, dict)


def order(setup, action, number):
    return NS(instrument_id=setup.request().instrument.id, account_id=setup.service.account_id,
              strategy_id=setup.strategy.strategy_id, client_order_id=ClientOrderId.from_str(f'O-{number}'),
              side=action.side, price=action.price, leaves_qty=action.quantity)


def test_keep_cancel_and_inflight_barrier_all_derive_from_cache(setup):
    original = setup.service.quote(setup.request())
    setup.orders.extend(order(setup, action, i) for i, action in enumerate(original.actions))
    assert setup.service.quote(setup.request()).actions == ()
    setup.orders[0].price = Price.from_str('98.00')
    plan = setup.service.quote(setup.request())
    assert len(plan.actions) == 6 and all(isinstance(a, CancelIntent) for a in plan.actions)
    setup.inflight.extend(setup.orders)
    setup.orders.clear()
    assert all(isinstance(a, CancelIntent) for a in setup.service.quote(setup.request()).actions)
    setup.inflight.clear()
    assert len(setup.service.quote(setup.request()).actions) == 6


def test_foreign_scope_refused_not_silently_filtered(setup):
    action = setup.service.quote(setup.request()).actions[0]
    foreign = order(setup, action, 1)
    foreign.account_id = AccountId.from_str('BINANCE-OTHER')
    setup.orders.append(foreign)
    with pytest.raises(ValueError, match='foreign order scope'):
        setup.service.quote(setup.request())


@pytest.mark.parametrize('volatility', ['0', 'NaN', 'invalid'])
def test_invalid_flat_asset_volatility_is_excluded(setup, volatility):
    ids = setup.service.instrument_ids
    setup.service._observations[ids[-1]]['volatility'] = volatility
    assert setup.service.quote(setup.request()).actions
    allocation = next(c for c in setup.native.calls if c[0] == 'allocations')
    assert D(allocation[1]) == D('9500')
    assert allocation[2] == ['0.1'] * 19
    risk = next(c[1] for c in setup.native.calls if c[0] == 'risk')
    assert risk['names'] == list(map(str, ids[:-1]))
    assert next(c[1] for c in setup.native.calls if c[0] == 'quantity')['allocation'] == '500'


def test_final_native_risk_gate_uses_actual_equity_five_percent(setup):
    setup.native.upper = '500.01'
    assert setup.service.quote(setup.request()).actions == ()
    setup.native.upper = '500'
    assert len(setup.service.quote(setup.request()).actions) == 6


@pytest.mark.parametrize('field, threshold', [('gross', '20000'), ('net', '10000')])
def test_native_endpoint_bound_alone_controls_permission(setup, field, threshold):
    # Isolate gross from the intentionally more conservative dollar-delta gate.
    if field == 'gross':
        setup.service.risk_limits['dollar_delta'] = D('3')
    setattr(setup.native, field, str(D(threshold) + D('.01')))
    assert setup.service.quote(setup.request()).actions == ()
    setattr(setup.native, field, threshold)
    assert len(setup.service.quote(setup.request()).actions) == 6


@pytest.mark.parametrize('field', ['gross_exposure_upper_bound', 'net_exposure_upper_bound'])
def test_native_endpoint_is_required_without_python_fallback(setup, field):
    original = setup.native.netting_portfolio_risk
    def missing(**kwargs):
        result = original(**kwargs)
        del result[field]
        return result
    setup.native.netting_portfolio_risk = missing
    with pytest.raises((KeyError, ValueError), match=field):
        setup.service.quote(setup.request())


def test_explicit_config_risk_limits_preserve_equity_pool_and_separate_targets(setup):
    from strategies.netting_service import NettingService
    config = dict(gross=2, net=1, dollar_delta=1.5, inventory_risk_fraction=.05,
                  RiskParity=.15, utilization=.5)
    service = NettingService(setup.native, account_id=setup.service.account_id,
        instrument_ids=setup.service.instrument_ids, runtime_universe=setup.service.runtime_universe,
        correlation=setup.service.correlation, risk_limits=config).bind(setup.strategy)
    for iid in service.instrument_ids:
        service.observe_quote(NS(instrument_id=iid, ts_event=1_000_000_000,
                                 bid_price=Price.from_str('99'), ask_price=Price.from_str('101')))
    assert service.quote(setup.request()).actions
    assert service.risk_limit_status['RiskParity'] == 'PER_SYMBOL_POSITION_EQUITY_FRACTION'
    assert service.risk_limits['RiskParity'] == D('.15')
    assert all(D(c[1]) == 10000 for c in setup.native.calls if c[0] == 'allocations')
    assert all(D(c[1][2]) == D('.5') for c in setup.native.calls if c[0] == 'check')
    config['inventory_risk_fraction'] = .9  # Constructor copied caller config.
    setup.native.upper = '500.01'
    assert service.quote(setup.request()).actions == ()


def test_dollar_delta_uses_conservative_native_gross_endpoint(setup):
    setup.native.gross = '15000.01'
    setup.native.net = '0'
    assert setup.service.quote(setup.request()).actions == ()
    setup.native.gross = '15000'
    assert setup.service.quote(setup.request()).actions


@pytest.mark.parametrize('field', ['gross_exposure_upper_bound', 'net_exposure_upper_bound',
                                  'pending_volatility_upper_bound'])
@pytest.mark.parametrize('value', ['NaN', 'Infinity', '-1'])
def test_invalid_native_bounds_fail_closed(setup, field, value):
    original = setup.native.netting_portfolio_risk
    def invalid(**kwargs):
        return dict(original(**kwargs), **{field: value})
    setup.native.netting_portfolio_risk = invalid
    with pytest.raises(ValueError, match=field):
        setup.service.quote(setup.request())


def test_epoch_change_discards_old_native_observation(setup):
    ids = setup.service.instrument_ids
    old_symbol = setup.service._symbol(ids[-1])
    setup.strategy.runtime_universe.member_epoch = lambda symbol: 2 if symbol == old_symbol else 1
    assert setup.service.quote(setup.request()).actions
    assert ids[-1] not in setup.service._observations
    allocation = next(c for c in setup.native.calls if c[0] == 'allocations')
    assert D(allocation[1]) == D('9500')
    assert allocation[2] == ['0.1'] * 19
    assert next(c[1] for c in setup.native.calls if c[0] == 'risk')['names'] == list(map(str, ids[:-1]))
    assert next(c[1] for c in setup.native.calls if c[0] == 'quantity')['allocation'] == '500'


def test_crossed_native_geometry_cannot_submit(setup):
    setup.service._observe = lambda *args, **kwargs: (dict(r='100', delta_bid_abs='0.01',
        delta_ask_abs='0.01', bid_levels=['102', '101', '100.5'], ask_levels=['102.01', '103', '104'],
        toxic=False, target_quality='VALID', mark_price='100', q_eff='0.125',
        z_obi='0.2', z_ofi='-0.3', predicted_direction='1', size_boost='0', vpin_scale='1', vpin_strong_pause=False, vpin_all_cancel=False), '100')
    assert setup.service.quote(setup.request()).actions == ()


def test_native_trade_converter_preserves_aggressor_and_timestamp(setup):
    from nautilus_trader.model import AggressorSide, TradeId, TradeTick
    tick = TradeTick(setup.service.instrument_ids[0], Price.from_str('100.00'),
        Quantity.from_str('0.010'), AggressorSide.SELL, TradeId.from_str('T-1'),
        1_001_000_000, 1_001_000_001)
    setup.service.observe_trade(tick)
    assert setup.native.calls[-1] == ('trade', ('100.00', '0.010', True, 1001))


def test_foreign_position_refused(setup):
    setup.positions.append(NS(instrument_id=setup.service.instrument_ids[0],
        account_id=setup.service.account_id, strategy_id=StrategyId.from_str('FOREIGN-001')))
    with pytest.raises(ValueError, match='foreign position scope'):
        setup.service.quote(setup.request())


def test_stale_native_volatility_not_replaced_by_proxy(setup):
    ids = setup.service.instrument_ids
    setup.service._observations[ids[-1]]['volatility_as_of_ms'] = -5000
    assert setup.service.quote(setup.request()).actions
    allocation = next(c for c in setup.native.calls if c[0] == 'allocations')
    assert D(allocation[1]) == D('9500')
    assert allocation[2] == ['0.1'] * 19
    assert next(c[1] for c in setup.native.calls if c[0] == 'risk')['names'] == list(map(str, ids[:-1]))
    assert next(c[1] for c in setup.native.calls if c[0] == 'quantity')['allocation'] == '500'


def test_native_correlation_observes_exact_names_and_snapshot_age(setup):
    class Correlations:
        def __init__(self): self.seen = []
        def observe(self, *args): self.seen.append(args)
        def snapshot_for_assets(self, names, now, age):
            assert (now, age) == (1000, 5000)
            assert names == list(map(str, setup.service.instrument_ids))
            return dict(names=names, rows=[['observed-native-only']], sample_count=30, timestamp_ms=now)
    owner = setup.service.correlation = Correlations()
    setup.service.observe_quote(real_quote(setup.service.instrument_ids[0]))
    assert owner.seen == [(str(setup.service.instrument_ids[0]), '100.00', 1000)]
    assert setup.service.quote(setup.request()).actions


def test_paused_exposure_keeps_correlation_observations_across_state_changes(setup):
    from strategies.netting_service import NettingService
    ids = setup.service.instrument_ids[:2]
    states = {'C0USDT': 'Active', 'C1USDT': 'Paused'}
    universe = NS(member_epoch=lambda _: 1, member_state=states.get)

    class Correlation:
        def __init__(self, names):
            self.names = names
            self.seen = []
            self.resets = []
        def reset(self, names):
            self.resets.append(names)
        def observe(self, *args):
            self.seen.append(args)
        def snapshot_for_assets(self, names, now, age):
            assert all(name in self.names for name in names)
            assert {row[0] for row in self.seen} >= set(names)
            return dict(names=names, rows=[], sample_count=30, timestamp_ms=now)

    setup.native.NettingCorrelations = Correlation
    setup.strategy.instrument_ids = ids
    setup.strategy.runtime_universe = universe
    service = NettingService(setup.native, account_id=setup.service.account_id,
        instrument_ids=ids, runtime_universe=universe).bind(setup.strategy)
    owner = service.correlation
    assert owner.names == list(map(str, ids))
    for iid in ids:
        service.observe_quote(real_quote(iid))
    models = dict(service._models)
    observations = dict(service._observations)
    assert service.correlation_snapshot(1000, ids)['names'] == list(map(str, ids))
    states['C1USDT'] = 'Active'
    service.sync_membership(ids)
    assert service._models == models
    assert service._observations == observations
    states['C1USDT'] = 'Paused'
    service.sync_membership(ids)
    assert owner.resets == []
    assert service.correlation_snapshot(1000, ids)['names'] == list(map(str, ids))


def test_critical_allocation_requires_real_target_reduction(setup):
    setup.native.netting_quantity = lambda **kwargs: dict(intent='AllocationCritical', buy_levels=[], sell_levels=[])
    with pytest.raises(RuntimeError, match='target reduction'):
        setup.service.quote(setup.request())


def test_applied_native_fill_uses_acceptance_history_and_feeds_sim(setup):
    from nautilus_trader.model import (OrderAccepted, OrderFilled, TraderId,
        VenueOrderId, TradeId, OrderType, LiquiditySide)
    from nautilus_trader.core import UUID4
    iid = setup.service.instrument_ids[0]
    coid = ClientOrderId.from_str('ACCEPTED-1')
    common = dict(trader_id=TraderId.from_str('TRADER-001'), strategy_id=setup.strategy.strategy_id,
                  instrument_id=iid, client_order_id=coid,
                  venue_order_id=VenueOrderId.from_str('V-1'), account_id=setup.service.account_id,
                  ts_init=1_000_000_000, reconciliation=False)
    accepted = OrderAccepted(**common, event_id=UUID4(), ts_event=1_000_000_000)
    fill = OrderFilled(**common, trade_id=TradeId.from_str('F-1'), order_side=OrderSide.BUY,
        order_type=OrderType.LIMIT, last_qty=Quantity.from_str('0.010'),
        last_px=Price.from_str('99.00'), currency=Currency.from_str('USDT'),
        liquidity_side=LiquiditySide.MAKER, event_id=UUID4(), ts_event=2_000_000_000,
        commission=Money.from_str('0.001 USDT'))
    cached = NS(instrument_id=iid, account_id=setup.service.account_id,
        strategy_id=setup.strategy.strategy_id, events=[accepted, fill], filled_qty=fill.last_qty,
        is_reduce_only=False, price=Price.from_str('99.00'), tags=['lattice_member_epoch:1'])
    setup.strategy.cache.order = lambda _: cached
    setup.strategy.cache.quote_ticks = lambda _: [
        NS(bid_price='199', ask_price='201', ts_event=1_500_000_000),
        NS(bid_price='99', ask_price='101', ts_event=999_000_000)]
    recorded, sim = [], []
    setup.service._model(iid).record_fill = lambda *args, **kwargs: recorded.append((args, kwargs))
    setup.service.attribution = NS(on_fill=lambda *args, **kwargs: sim.append((args, kwargs)))
    setup.service.observe_accepted(accepted)
    setup.service.observe_fill(fill)
    assert recorded == [(('100', '99.00', 1000, 2000),
                         dict(event_id=str(fill.event_id), accepted_epoch=1))]
    assert sim == [((str(iid), 'F-1', '99.00', '0.010', 'BUY', str(fill.commission.as_decimal()), 'USDT',
                    2_000_000_000, 'MAKER_ENTRY'), dict(liquidity_side='MAKER'))]
    setup.strategy.cache.quote_ticks = lambda _: []
    setup.service.observe_fill(fill)
    assert len(recorded) == 1  # No fill-time midpoint substitution.
    setup.strategy.runtime_universe.member_epoch = lambda _: 2
    with pytest.raises(ValueError, match='accepted membership epoch'):
        setup.service.observe_fill(fill)
    assert len(recorded) == 1  # Delayed first fill cannot feed a re-added model.


def test_critical_allocation_calls_native_target_owner(setup):
    calls = []
    setup.strategy.request_target_reduction_budget = lambda *args, **kwargs: calls.append(args)
    setup.native.netting_quantity = lambda **kwargs: dict(intent='AllocationCritical', buy_levels=[], sell_levels=[])
    assert setup.service.quote(setup.request()).actions == ()
    assert calls[0] == (setup.service.instrument_ids[0], '500', setup.service.account_id,
                        Currency.from_str('USDT'), 1_000_000_000, 5000)


def test_missing_native_owner_comparison_denies_bind(setup):
    from strategies.netting_service import NettingService
    service = NettingService(setup.native, account_id=setup.service.account_id,
        instrument_ids=setup.service.instrument_ids, runtime_universe=setup.service.runtime_universe)
    setup.strategy.cache = NS()
    with pytest.raises(RuntimeError, match='owner comparison unavailable'):
        service.bind(setup.strategy)
    assert service._strategy is None


def test_fresh_wrappers_with_same_native_owner_are_allowed(setup):
    setup.strategy.cache = NS(**vars(setup.strategy.cache))
    setup.strategy.portfolio = NS(**vars(setup.strategy.portfolio))
    assert setup.service.quote(setup.request()).actions


def test_request_inventory_mismatch_rejected_before_model_observation(setup):
    from dataclasses import replace
    before = list(setup.native.calls)
    with pytest.raises(ValueError, match='net position disagrees'):
        setup.service.quote(replace(setup.request(), net_position=D('0.250000001')))
    assert setup.native.calls == before


def test_every_inventory_query_is_explicitly_account_scoped(setup):
    seen = []
    def position(iid, *, account_id):
        assert account_id == setup.service.account_id
        seen.append(iid)
        return D('0.25') if iid == setup.service.instrument_ids[0] else D('0')
    setup.service.portfolio.net_position = position
    setup.service.quote(setup.request())
    assert set(seen) == set(setup.service.instrument_ids)


def test_missing_min_quantity_has_no_increment_fallback(setup):
    from dataclasses import replace
    original = setup.request().instrument
    missing = NS(id=original.id, min_quantity=None)
    setup.service.cache.instrument = lambda _: missing
    before = list(setup.native.calls)
    with pytest.raises(ValueError, match='min_quantity required'):
        setup.service.quote(replace(setup.request(), instrument=missing))
    assert setup.native.calls == before


@pytest.mark.parametrize('message', ['Missing common correlation price buckets',
    'Need at least 30 common consecutive correlation returns'])
def test_documented_native_correlation_warmup_is_expected(setup, message):
    from strategies.netting_service import PendingMarketData
    def pending(*_):
        raise ValueError('Invalid configuration: ' + message)
    setup.service.correlation = pending
    with pytest.raises(PendingMarketData):
        setup.service.correlation_snapshot(1000)


def test_genuine_correlation_error_propagates(setup):
    def broken(*_):
        raise ValueError('matrix dimensions corrupt')
    setup.service.correlation = broken
    with pytest.raises(ValueError, match='dimensions corrupt'):
        setup.service.correlation_snapshot(1000)


def test_real_unregistered_strategy_getters_deny_before_binding(setup):
    strategy = L2InventoryMM(setup.service.instrument_ids,
                           setup.service.runtime_universe, setup.service)
    for name in ('cache', 'portfolio'):
        with pytest.raises(RuntimeError, match='registered'):
            getattr(strategy, name)


@pytest.mark.parametrize('module, name', [('nautilus_trader.common', 'Cache'),
                                         ('nautilus_trader.portfolio', 'Portfolio')])
def test_loaded_native_owner_comparison_contract(module, name):
    # Deliberately RED against an old installed wheel: source is not runtime proof.
    from importlib import import_module
    cls = getattr(import_module(module), name)
    assert callable(getattr(cls, 'shares_owner', None)), f'loaded {name} owner API missing'


def test_unknown_native_model_status_is_not_warmup(setup):
    model = setup.service._model(setup.service.instrument_ids[0])
    model.quote = lambda *_, **kwargs: {'status': 'CORRUPT'}
    with pytest.raises(ValueError, match='unexpected native model status'):
        setup.service.observe_quote(real_quote(setup.service.instrument_ids[0]))


@pytest.mark.parametrize('field', ['min_notional', 'max_quantity', 'min_price', 'max_price'])
def test_missing_venue_metadata_never_uses_synthetic_limits(setup, field):
    from dataclasses import replace
    instrument = setup.request().instrument
    attrs = {key: getattr(instrument, key) for key in
             ('id', 'min_quantity', 'max_quantity', 'min_notional', 'max_notional',
              'min_price', 'max_price', 'size_increment', 'price_increment')}
    attrs[field] = None
    missing = NS(**attrs)
    setup.service.cache.instrument = lambda _: missing
    with pytest.raises(ValueError, match=field + ' required'):
        setup.service.quote(replace(setup.request(), instrument=missing))


def test_membership_with_native_universe_resets_once_without_replacing_owner(setup):
    import lattice_py
    from strategies.netting_service import NettingService
    ids = setup.service.instrument_ids[:2]
    universe = lattice_py.RuntimeUniverse(['C0USDT', 'C1USDT'])
    resets = []
    correlation = NS(reset=lambda names: resets.append(names))
    owner = NettingService(setup.native, account_id=setup.service.account_id,
                          instrument_ids=ids, runtime_universe=universe, correlation=correlation)
    owner._model(ids[0])
    owner.sync_membership(ids[:1])
    assert owner.correlation is correlation
    assert resets == [[str(ids[0])]]
    assert owner.instrument_ids == ids[:1]
    assert owner._models == {} and owner._observations == {}
    model = owner._model(ids[0])
    owner.sync_membership(ids[:1])
    assert owner._model(ids[0]) is model and len(resets) == 1


def test_partial_native_membership_resets_existing_correlation_and_models(setup):
    import lattice_py
    from strategies.netting_service import NettingService
    ids = setup.service.instrument_ids[:2]
    universe = lattice_py.RuntimeUniverse(['C0USDT', 'C1USDT'])
    owner = NettingService(lattice_py, account_id=setup.service.account_id,
                          instrument_ids=ids, runtime_universe=universe)
    correlation = owner.correlation
    owner._model(ids[0])
    owner.sync_membership(ids[:1])
    assert owner.correlation is correlation
    assert owner.instrument_ids == ids[:1]
    assert owner._models == {} and owner._observations == {}
    model = owner._model(ids[0])
    owner.sync_membership(ids[:1])
    assert owner._model(ids[0]) is model


def test_native_active_warming_scope_does_not_require_paused_preload_models(setup):
    import lattice_py
    ids = setup.service.instrument_ids
    universe = lattice_py.RuntimeUniverse(['C' + str(i) + 'USDT' for i in range(20)])
    for i in range(2, 20):
        universe.pause('C' + str(i) + 'USDT')
    setup.service.runtime_universe = setup.strategy.runtime_universe = universe
    setup.service.correlation = NS(reset=lambda names: None,
        snapshot=lambda now, age: dict(rows=[['1', '0'], ['0', '1']], sample_count=30, timestamp_ms=now))
    setup.service.sync_membership(ids)
    existing_models = dict(setup.service._models)
    for iid in ids[:2]:
        setup.service.observe_quote(NS(instrument_id=iid, ts_event=1_000_000_000,
                                 bid_price=Price.from_str('99'), ask_price=Price.from_str('101')))
    # Paused models remain warm, but are excluded from the allocation scope.
    assert setup.service._allocation_ids() == ids[:2]
    assert setup.service._models == existing_models


def test_partial_ready_keeps_exposed_and_ordered_assets_in_risk_scope(setup):
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {iid: iid not in ids[1:4] for iid in ids}
    for iid in ids[1:4]:
        setup.service._observations.pop(iid)
    setup.service.portfolio.net_position = lambda iid, *, account_id: (
        D('0.25') if iid in (ids[0], ids[1]) else D('0'))
    setup.inflight.append(NS(instrument_id=ids[2], account_id=setup.service.account_id,
                             strategy_id=setup.strategy.strategy_id, client_order_id='pending'))
    assert setup.service._risk_ids(1000, setup.service._orders()) == tuple(
        iid for iid in ids if iid != ids[3])


@pytest.mark.parametrize('sigma', ['0', 'NaN', 'invalid'])
def test_invalid_volatility_cancels_existing_owned_makers_on_decision(setup, sigma):
    action = setup.service.quote(setup.request()).actions[0]
    existing = order(setup, action, 1)
    existing.is_post_only = True
    setup.orders.append(existing)
    strategy = setup.strategy
    iid = setup.service.instrument_ids[0]
    strategy._symbols = {iid: setup.service._symbol(iid)}
    strategy.last_observed = {}
    strategy.account_id = setup.service.account_id
    strategy.controller = NS(ready=lambda _: True)
    strategy.require_quote_service = lambda: setup.service
    strategy.cache.instrument_status = lambda _: NS(is_trading=True)
    strategy.cache.orders_open = lambda **_: setup.orders
    strategy.cache.orders_inflight = lambda **_: setup.inflight
    cancelled = []
    strategy.cancel_order = cancelled.append
    setup.native.sigma = sigma
    L2InventoryMM._decide_quote(strategy, iid, 1_000_000_000)
    assert cancelled == [existing.client_order_id]


@pytest.mark.parametrize('exposure', ['position', 'open', 'inflight', 'unknown', 'nonfinite'])
@pytest.mark.parametrize('path', ['quote', 'protection'])
def test_unready_exposure_blocks_quote_and_protection(setup, exposure, path):
    from strategies.netting_service import PendingMarketData
    ids = setup.service.instrument_ids
    setup.service._observations.pop(ids[1])
    if exposure == 'position':
        setup.positions.append(NS(instrument_id=ids[1], account_id=setup.service.account_id,
                                  strategy_id=setup.strategy.strategy_id))
    elif exposure in ('open', 'inflight'):
        getattr(setup, 'orders' if exposure == 'open' else 'inflight').append(
            NS(instrument_id=ids[1], account_id=setup.service.account_id,
               strategy_id=setup.strategy.strategy_id, client_order_id='other'))
    else:
        setup.service.portfolio.net_position = lambda iid, *, account_id: (
            (None if exposure == 'unknown' else D('NaN')) if iid == ids[1]
            else D('.25') if iid == ids[0] else D(0))
    setup.strategy.request_target_reduction_budget = lambda *args, **kwargs: pytest.fail('unsafe protection')
    with pytest.raises(PendingMarketData):
        if path == 'quote':
            from dataclasses import replace
            setup.service.quote(replace(setup.request(), open_orders=(), inflight_orders=()))
        else:
            setup.service._protection_budget(ids[0])
    assert not any(c[0] in ('allocations', 'risk') for c in setup.native.calls)


def test_book_ready_flat_asset_without_volatility_does_not_block_quote(setup):
    ids = setup.service.instrument_ids
    setup.service._observations.pop(ids[1])
    setup.service.quote(setup.request())
    risk = [c[1] for c in setup.native.calls if c[0] == 'risk'][-1]
    assert str(ids[1]) not in risk['names']
    assert str(ids[0]) in risk['names']


def test_partial_ready_uses_only_its_reserved_equity_share(setup):
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {ids[0]: True}
    for iid in ids[1:]:
        setup.service._observations.pop(iid)
    setup.service.quote(setup.request())
    allocation = [c for c in setup.native.calls if c[0] == 'allocations'][-1]
    assert D(allocation[1]) == D('500')
    assert allocation[2] == ['0.1']
    risk = [c[1] for c in setup.native.calls if c[0] == 'risk'][-1]
    assert risk['names'] == [str(ids[0])]


def test_unready_exposure_or_pending_order_blocks_without_fabricated_allocation(setup):
    from strategies.netting_service import PendingMarketData
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: (
        D('0.25') if iid in (ids[0], ids[1]) else D('0'))
    for side, number in ((OrderSide.BUY, 1), (OrderSide.SELL, 2)):
        setup.inflight.append(NS(instrument_id=ids[2], account_id=setup.service.account_id,
            strategy_id=setup.strategy.strategy_id, client_order_id=f'other-{number}',
            side=side, leaves_qty=Quantity.from_str('0.010'), price=Price.from_str('100.00')))
    class Correlation:
        def snapshot_for_assets(self, names, now, age):
            assert names == list(map(str, ids[:3]))
            return dict(names=names, rows=[['1', '0', '0'], ['0', '1', '0'],
                                          ['0', '0', '1']], sample_count=30, timestamp_ms=now)
    setup.service.correlation = Correlation()
    request = setup.request()
    from dataclasses import replace
    assert setup.service._risk_ids(1000, setup.service._orders()) == ids[:3]
    with pytest.raises(PendingMarketData, match='RISK_NOT_ALLOCATED'):
        setup.service.quote(replace(request, inflight_orders=()))
    assert not any(c[0] in ('allocations', 'risk') for c in setup.native.calls)


def test_unready_flat_assets_without_volatility_block_unknown_budget(setup):
    from strategies.netting_service import PendingMarketData
    from dataclasses import replace
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: (
        D('0.25') if iid in ids[:2] else D('0'))
    setup.inflight.append(NS(instrument_id=ids[2], account_id=setup.service.account_id,
        strategy_id=setup.strategy.strategy_id, client_order_id='other',
        side=OrderSide.BUY, leaves_qty=Quantity.from_str('0.010'), price=Price.from_str('100.00')))
    for iid in ids[3:]:
        setup.service._observations.pop(iid)
    with pytest.raises(PendingMarketData, match='FULL_UNIVERSE_MMRS_VOLATILITY_UNAVAILABLE'):
        setup.service.quote(replace(setup.request(), inflight_orders=()))
    assert not any(c[0] == 'allocations' for c in setup.native.calls)


def test_inactive_passive_reduce_plan_uses_epoch_permit_and_native_capacity(setup):
    universe = setup.service.runtime_universe
    universe.admitted = lambda _: False
    calls = []
    universe.admitted_inactive_passive_reduce_only = lambda *args: calls.append(args) or True
    setup.native.netting_quantity = lambda **kw: dict(intent='ReduceOnlyAsk', buy_levels=[],
        sell_levels=[dict(price='101.00', quantity='0.010')])
    capacity = []
    setup.native.netting_reduce_capacity = lambda *args: capacity.append(args) or True
    plan = setup.service.quote(setup.request())
    assert len(plan.actions) == 1 and plan.actions[0].reduce_only
    assert plan.actions[0].side == OrderSide.SELL
    assert calls == [('C0USDT', 1, True, True)]
    assert capacity == [('0.25', '-0.010', '0')]


def test_risk_ids_use_strategy_ready_not_model_observation(setup):
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {ids[1]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: D('0')
    assert setup.service._risk_ids(1000, ()) == (ids[1],)


def test_risk_ids_unknown_position_fails_closed(setup):
    from strategies.netting_service import PendingMarketData
    setup.strategy.ready_status = {}
    setup.service.portfolio.net_position = lambda iid, *, account_id: None
    with pytest.raises(PendingMarketData, match='NT_POSITION_UNAVAILABLE'):
        setup.service._risk_ids(1000, setup.service._orders())


def test_reduce_rejects_pending_wrong_direction_even_if_native_accepts(setup):
    setup.native.netting_quantity = lambda **kw: dict(intent='ReduceOnlyAsk', buy_levels=[],
        sell_levels=[dict(price='101.00', quantity='0.010')])
    setup.native.netting_reduce_capacity = lambda *args: True
    action = NS(side=OrderSide.BUY, price=Price.from_str('99.00'), quantity=Quantity.from_str('0.010'))
    pending = order(setup, action, 99)
    pending.is_reduce_only = True
    setup.orders.append(pending)
    with pytest.raises(ValueError, match='pending reduce direction'):
        setup.service.quote(setup.request())


def test_request_book_wrapper_is_not_authority(setup):
    from dataclasses import replace
    # A separate real native book must not replace the book read from bound Cache.
    stale = OrderBook(setup.request().instrument.id, BookType.L2_MBP)
    assert setup.service.quote(replace(setup.request(), book=stale)).actions


def test_optional_venue_max_notional_is_not_an_invented_cap(setup):
    from dataclasses import replace
    original = setup.request().instrument
    values = original.to_dict()
    values['max_notional'] = None
    instrument = CryptoPerpetual.from_dict(values)
    setup.service.cache.instrument = lambda _: instrument
    assert setup.service.quote(replace(setup.request(), instrument=instrument)).actions


def test_plan_binds_native_cache_generation_and_event_time(setup):
    plan = setup.service.quote(setup.request())
    assert plan.cache_generation == 7
    assert plan.decision_ts_ns == setup.request().ts_event


def test_generation_change_during_risk_denies_plan(setup):
    from strategies.netting_service import PendingMarketData
    original = setup.native.netting_portfolio_risk
    def changed(**kwargs):
        setup.service.cache.state_generation = lambda: 8
        return original(**kwargs)
    setup.native.netting_portfolio_risk = changed
    with pytest.raises(PendingMarketData, match='NT_CACHE_GENERATION_CHANGED'):
        setup.service.quote(setup.request())


@pytest.mark.parametrize('liquidity, reduce, tags, expected', [
    ('MAKER', False, [], 'MAKER_ENTRY'), ('MAKER', True, [], 'MAKER_CLOSE'),
    ('TAKER', True, ['MARKET_EXIT'], 'FLATTEN'),
    ('TAKER', True, [], None), ('TAKER', False, ['MARKET_EXIT'], None),
    ('NO_LIQUIDITY_SIDE', False, [], None),
])
def test_semantic_fill_role_never_relabels_unknown_taker(setup, liquidity, reduce, tags, expected):
    from nautilus_trader.model import LiquiditySide
    order = NS(is_reduce_only=reduce, tags=tags)
    event = NS(liquidity_side=getattr(LiquiditySide, liquidity))
    if expected is None:
        with pytest.raises(ValueError, match='provenance'):
            setup.service._fill_role(order, event)
    else:
        assert setup.service._fill_role(order, event) == expected


@pytest.mark.parametrize('tags', [[], ['lattice_member_epoch:-1'],
    ['lattice_member_epoch:18446744073709551616'], ['lattice_member_epoch:１'],
    ['lattice_member_epoch:1', 'lattice_member_epoch:1']])
def test_missing_or_ambiguous_membership_provenance_rejected(setup, tags):
    with pytest.raises(ValueError, match='order tag required'):
        setup.service._accepted_epoch(NS(tags=tags))


def test_explicit_levels_and_multiplier_control_venue_derived_baseline(setup):
    from strategies.netting_service import NettingService
    service = NettingService(setup.native, account_id=setup.service.account_id,
        instrument_ids=setup.service.instrument_ids, runtime_universe=setup.service.runtime_universe,
        correlation=setup.service.correlation, num_levels=2, baseline_multiplier='6').bind(setup.strategy)
    for iid in service.instrument_ids:
        service.observe_quote(NS(instrument_id=iid, ts_event=1_000_000_000,
                                 bid_price=Price.from_str('99'), ask_price=Price.from_str('101')))
    plan = service.quote(setup.request())
    assert len(plan.actions) == 4
    values = next(c[1] for c in setup.native.calls if c[0] == 'quantity')
    assert list(map(D, values['baseline'])) == [D('3')] * 2


def test_loaded_native_fill_observation_is_epoch_bound_and_duplicate_safe():
    # Acceptance gate for the parent-owned MMRS bounded observation extension.
    # Intentionally fails against the stale wheel; no test-local dedupe ledger.
    import lattice_py
    model = lattice_py.NettingModel('BTCUSDT-PERP.BINANCE', membership_epoch=2)
    model.record_fill('100', '99', 1000, 2000, event_id='fill-1', accepted_epoch=2)
    try:
        model.record_fill('100', '99', 1000, 2000, event_id='fill-1', accepted_epoch=2)
    except ValueError:
        pass  # Explicit rejection or idempotent return are both safe.
    with pytest.raises(ValueError, match='MEMBERSHIP_EPOCH_MISMATCH'):
        model.record_fill('100', '99', 1000, 2000, event_id='old-epoch', accepted_epoch=1)
    snapshot = model.quote('100', '0', [('99', '1')], [('101', '1')], 2000)
    assert snapshot['kappa_sample_count'] == 1


def test_loaded_native_quote_emits_configured_linear_layers():
    import lattice_py
    model = lattice_py.NettingModel('LAYERS', num_levels=2)
    for now, mid in ((1000, '100'), (2000, '100.01'), (3000, '99.99')):
        model.observe_price(mid, now)
        result = model.quote(mid, '0', [('99', '1')], [('101', '1')], now)
    assert result['status'] == 'READY'
    assert len(result['bid_levels']) == len(result['ask_levels']) == 2
    for index, (bid, ask) in enumerate(zip(result['bid_levels'], result['ask_levels']), 1):
        assert D(bid) == D(result['r']) - index * D(result['delta_bid_abs'])
        assert D(ask) == D(result['r']) + index * D(result['delta_ask_abs'])


def test_loaded_native_sim_preserves_liquidity_separately_and_deduplicates_trade():
    import lattice_py
    attribution = lattice_py.NettingAttribution()
    attribution.on_quote('BTCUSDT-PERP.BINANCE', 99., 101., 1_000_000_000)
    args = ('BTCUSDT-PERP.BINANCE', 'F-1', '99.00', '.01', 'BUY', None, None,
            2_000_000_000, 'MAKER_ENTRY')
    attribution.on_fill(*args, liquidity_side='MAKER')
    try:
        attribution.on_fill(*args, liquidity_side='MAKER')
    except ValueError:
        pass
    snapshot = attribution.snapshot()
    assert snapshot['fill_updates'] == 1
    assert snapshot['nt_raw'][0]['role'] == 'MAKER_ENTRY'
    assert snapshot['nt_raw'][0]['liquidity_side'] == 'MAKER'


def test_baseline_is_derived_from_actual_venue_minimum(setup):
    setup.service.quote(setup.request())
    values = next(c[1] for c in setup.native.calls if c[0] == 'quantity')
    assert D(values['min_notional']) == D('.5')
    assert list(map(D, values['baseline'])) == [D('2')] * 3


def test_critical_observation_only_does_not_call_protection(setup):
    from strategies.netting_service import PendingMarketData
    calls = []
    setup.strategy.execution_enabled = False
    setup.strategy.request_target_reduction = lambda *args: calls.append(args)
    setup.native.netting_quantity = lambda **_: dict(intent='AllocationCritical')
    with pytest.raises(PendingMarketData, match='PROTECTION_REQUIRED_EXECUTION_DISABLED'):
        setup.service.quote(setup.request())
    assert calls == []


@pytest.fixture
def canonical_attribution():
    from importlib.util import module_from_spec, spec_from_file_location
    path = Path(__file__).resolve().parents[2] / 'target/release/lattice_py.so'
    spec = spec_from_file_location('lattice_py', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.NettingAttribution()


def real_quote(iid, ts=1_000_000_000):
    from nautilus_trader.model import QuoteTick
    return QuoteTick(iid, Price.from_str('99.00'), Price.from_str('101.00'),
                     Quantity.from_str('1'), Quantity.from_str('1'), ts, ts)


def test_sim_callback_only_not_l2_cache_replay(setup, canonical_attribution):
    from dataclasses import replace
    owner = canonical_attribution
    calls = []
    def on_quote(*args):
        calls.append(args)
        return owner.on_quote(*args)
    setup.service.attribution = NS(on_quote=on_quote,
                                   toxicity_signal=lambda *args: {'circuit_level': None})
    iid = setup.service.instrument_ids[0]
    tick = real_quote(iid)
    setup.service.cache.quote = lambda _: tick
    setup.service.observe_quote(tick)
    setup.service.quote(setup.request())
    setup.service.quote(setup.request())
    setup.service.cache.quote = lambda _: real_quote(iid, 999_000_000)
    setup.service.quote(setup.request())
    assert calls == [(str(iid), 99.0, 101.0, tick.ts_event)]
    tick = real_quote(iid, 1_001_000_000)
    setup.service.observe_quote(tick)
    setup.service.quote(replace(setup.request(), ts_event=tick.ts_event))
    assert len(calls) == 2
    before = owner.snapshot()['quote_updates']
    setup.service.observe_quote(tick)
    assert owner.snapshot()['quote_updates'] == before


def test_markout_timer_nt_clock_no_cached_mid(setup, canonical_attribution):
    owner = canonical_attribution
    iid = setup.service.instrument_ids[0]
    owner.on_quote(str(iid), 99.0, 101.0, 1_000_000_000)
    owner.on_fill(str(iid), 'timer-fill', '99', '1', 'BUY', None, None,
                  1_000_000_001, 'MAKER_ENTRY', liquidity_side='MAKER')
    calls = []
    def resolve(*args):
        calls.append(args)
        return owner.resolve_markouts(*args)
    setup.service.attribution = NS(resolve_markouts=resolve, snapshot=owner.snapshot)
    setup.strategy.clock.timestamp_ns = lambda: 3_000_000_000
    setup.service.cache.quote = lambda _: pytest.fail('timer read cached L1')
    assert setup.service.refresh_protection() is False
    assert calls == [(str(iid), 3_000_000_000, None)]
    snapshot = owner.snapshot()['native_sim']
    assert snapshot['markout_sample_counts'][0] == 0
    assert snapshot['markout_unavailable_counts'][0] == 1


def test_owner_mismatch_refused(setup):
    setup.strategy.cache = object()
    with pytest.raises(RuntimeError, match='owner changed'):
        setup.service.quote(setup.request())
