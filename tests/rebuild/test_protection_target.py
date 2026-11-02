from decimal import Decimal
from nautilus_trader.model import Currency
from types import SimpleNamespace
import pytest
from tests.rebuild.test_service import setup
from strategies.netting_service import PendingMarketData


def test_native_target_getter_projects_actual_core_target():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / 'vendor/nautilus-trader/crates/trading/src/python/strategy.rs').read_text()
    assert 'fn target_reduction_instrument(&self) -> Option<InstrumentId>' in source
    assert 'self.inner().core.market_exit_target.map(|(instrument_id,_)|instrument_id)' in ''.join(source.split())


def capture_budget(setup):
    captured = []
    setup.strategy.request_target_reduction_budget = lambda *args, **kwargs: captured.append((args, kwargs))
    return captured


def test_equal_policy_protection_matches_reserved_quote_budget_with_unready_exposure(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.service.allocation_policy = 'equal'
    setup.strategy.target_reduction_instrument = ids[0]
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: Decimal('1') if iid in ids[:2] else Decimal('0')
    setup.native.netting_allocations = lambda *_: pytest.fail('inverse allocation called')
    assert setup.service.refresh_protection()
    assert Decimal(captured[0][0][1]) == Decimal('500')


def test_equal_policy_rounds_down_nonterminating_share(setup):
    from decimal import localcontext
    setup.service.instrument_ids = setup.service.instrument_ids[:3]
    share = setup.service._equal_allocation(Decimal('1'))
    with localcontext() as ctx:
        ctx.prec = 60
        assert share * 3 <= Decimal('1')
        assert share > Decimal('0.333333333333333333333333333')


def test_equal_protection_keeps_riskparity_cap(setup):
    captured = capture_budget(setup)
    setup.service.allocation_policy = 'equal'
    setup.service.risk_limits['RiskParity'] = Decimal('0.01')
    setup.strategy.target_reduction_instrument = setup.service.instrument_ids[0]
    assert setup.service.refresh_protection()
    assert Decimal(captured[0][0][1]) == Decimal('100')


def test_protection_target_passes_fresh_account_budget_not_fixed_quantity(setup):
    captured = capture_budget(setup)
    setup.native.netting_quantity = lambda **_: dict(intent='AllocationCritical')
    setup.service.quote(setup.request())
    args, kwargs = captured[0]
    assert args == (setup.service.instrument_ids[0], '500', setup.service.account_id,
                    Currency.from_str('USDT'), 1_000_000_000, 5000)
    assert kwargs == {'safety_fraction': .8}


def test_partial_ready_critical_protection_uses_quote_allocation(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.ready_status = {ids[0]: True}
    setup.native.netting_allocations = lambda capital, sigmas: [capital] * len(sigmas)
    setup.native.netting_quantity = lambda **kwargs: (
        setup.native.calls.append(('critical_allocation', kwargs['allocation'])) or
        dict(intent='AllocationCritical'))
    setup.service.quote(setup.request())
    assert Decimal(captured[0][0][1]) == Decimal('500')
    assert Decimal(setup.native.calls[-1][1]) == Decimal('500')


def test_observation_only_critical_target_has_no_protection_side_effect(setup):
    captured = capture_budget(setup)
    setup.strategy.execution_enabled = False
    setup.native.netting_quantity = lambda **_: dict(intent='AllocationCritical')
    with pytest.raises(PendingMarketData, match='PROTECTION_REQUIRED_EXECUTION_DISABLED'):
        setup.service.quote(setup.request())
    assert captured == []


def test_refresh_reads_native_target_and_recomputes_same_account_equity(setup):
    captured = capture_budget(setup)
    setup.strategy.target_reduction_instrument = setup.service.instrument_ids[0]
    setup.strategy.portfolio.equity = lambda **kw: { 'USDT': SimpleNamespace(as_decimal=lambda: Decimal('8000')) }
    setup.service.refresh_protection()
    setup.strategy.clock.timestamp_ns = lambda: 1_500_000_000
    setup.service.refresh_protection()
    assert len(captured) == 2
    assert [args[4] for args, _ in captured] == [1_000_000_000, 1_500_000_000]
    assert all(args[2] == setup.service.account_id for args, _ in captured)
    assert all(call[1] == '8000' for call in setup.native.calls if call[0] == 'allocations')
    assert setup.service._observations[setup.service.instrument_ids[0]]['as_of_ms'] == 1000


@pytest.mark.parametrize('stale', ['volatility', 'quote'])
def test_refresh_never_restamps_stale_inputs(setup, stale):
    captured = capture_budget(setup)
    setup.strategy.target_reduction_instrument = setup.service.instrument_ids[0]
    setup.strategy.clock.timestamp_ns = lambda: 2_001_000_000
    if stale == 'volatility':
        setup.service.cache.quote = lambda iid: SimpleNamespace(ts_event=2_001_000_000)
        for output in setup.service._observations.values():
            output['as_of_ms'] = 2001
    else:
        for output in setup.service._observations.values():
            output['volatility_as_of_ms'] = 2001
    with pytest.raises(PendingMarketData, match='VOLATILITY|QUOTE'):
        setup.service.refresh_protection()
    assert captured == []


@pytest.mark.parametrize('volatility', ['0', 'NaN', 'invalid'])
def test_refresh_rejects_invalid_target_volatility(setup, volatility):
    captured = capture_budget(setup)
    iid = setup.service.instrument_ids[0]
    setup.strategy.target_reduction_instrument = iid
    setup.service._observations[iid]['volatility'] = volatility
    with pytest.raises(PendingMarketData, match='VOLATILITY'):
        setup.service.refresh_protection()
    assert captured == []


def test_refresh_protects_when_unready_exposure_has_fresh_data(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: Decimal('1') if iid in ids[:2] else Decimal('0')
    assert setup.service.refresh_protection() is True
    allocation = next(call for call in setup.native.calls if call[0] == 'allocations')
    assert Decimal(allocation[1]) == Decimal('10000')
    assert allocation[2] == ['0.1'] * 20
    assert captured[0][0][:3] == (ids[0], '500', setup.service.account_id)


@pytest.mark.parametrize('full,partial,expected', [('1400', '500', '500'), ('300', '500', '300')])
def test_fallback_caps_full_allocation_by_eligible_partial_target(setup, full, partial, expected):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: Decimal('1') if iid in ids[:2] else Decimal('0')
    calls = []
    def allocations(capital, sigmas):
        calls.append((capital, len(sigmas)))
        return [full if len(sigmas) == 20 else partial] * len(sigmas)
    setup.native.netting_allocations = allocations
    assert setup.service.refresh_protection() is True
    assert Decimal(captured[0][0][1]) == Decimal(expected)
    assert {(Decimal(capital), count) for capital, count in calls} == {(Decimal('10000'), 20), (Decimal('500'), 1)}


def test_fallback_without_eligible_target_uses_native_full_allocation(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.strategy.ready_status = {ids[1]: True}
    calls = []
    def allocations(capital, sigmas):
        calls.append((capital, len(sigmas)))
        return ['700'] * len(sigmas)
    setup.native.netting_allocations = allocations
    assert setup.service.refresh_protection() is True
    assert Decimal(captured[0][0][1]) == Decimal('700')
    assert [(Decimal(capital), count) for capital, count in calls] == [(Decimal('10000'), 20)]


@pytest.mark.parametrize('stale', ['volatility', 'quote'])
def test_fallback_rejects_stale_unready_exposure_data(setup, stale):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.strategy.ready_status = {ids[0]: True}
    setup.service.portfolio.net_position = lambda iid, *, account_id: Decimal('1') if iid in ids[:2] else Decimal('0')
    if stale == 'volatility':
        setup.service._observations[ids[1]]['volatility_as_of_ms'] = -1
    else:
        setup.service.cache.quote = lambda iid: SimpleNamespace(ts_event=-1 if iid == ids[1] else 1_000_000_000)
    with pytest.raises(PendingMarketData, match='VOLATILITY|QUOTE'):
        setup.service.refresh_protection()
    assert captured == []


@pytest.mark.parametrize('state,risk', [('Paused', 'pending'), ('Draining', 'position')])
@pytest.mark.parametrize('data', ['valid', 'volatility', 'quote'])
def test_fallback_includes_inactive_risk_members(setup, state, risk, data):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    target, exposed = ids[:2]
    setup.strategy.target_reduction_instrument = target
    setup.strategy.ready_status = {target: True}
    symbol = setup.service._symbol(exposed)
    setup.service.runtime_universe.member_state = lambda s: state if s == symbol else 'Active'
    if risk == 'pending':
        from nautilus_trader.model import ClientOrderId
        setup.inflight.append(SimpleNamespace(instrument_id=exposed, account_id=setup.service.account_id,
            strategy_id=setup.strategy.strategy_id, client_order_id=ClientOrderId.from_str('PENDING-1')))
    else:
        setup.positions.append(SimpleNamespace(instrument_id=exposed, account_id=setup.service.account_id,
                                               strategy_id=setup.strategy.strategy_id))
    setup.service._observations[exposed]['volatility'] = '0.2'
    if data == 'volatility':
        setup.service._observations[exposed]['volatility_as_of_ms'] = -1
    elif data == 'quote':
        setup.service.cache.quote = lambda iid: SimpleNamespace(ts_event=-1 if iid == exposed else 1_000_000_000)
    if data != 'valid':
        with pytest.raises(PendingMarketData, match='VOLATILITY|QUOTE'):
            setup.service.refresh_protection()
        assert captured == []
        return
    calls = []
    def allocations(capital, sigmas):
        calls.append((Decimal(capital), list(sigmas)))
        return ['1400' if len(sigmas) == 20 else '500'] * len(sigmas)
    setup.native.netting_allocations = allocations
    assert setup.service.refresh_protection() is True
    assert calls[0][0] == Decimal('10000')
    assert len(calls[0][1]) == 20 and calls[0][1][1] == '0.2'
    assert calls[1] == (Decimal('500'), ['0.1'])
    assert Decimal(captured[0][0][1]) == Decimal('500')


def test_refresh_no_native_target_does_not_touch_cache(setup):
    setup.strategy.target_reduction_instrument = None
    setup.service.cache.quote = lambda _: pytest.fail('inactive protection read cache')
    assert setup.service.refresh_protection() is False


def test_paused_native_target_keeps_active_warming_allocation_scope(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.service.runtime_universe.member_state = lambda symbol: 'Paused' if symbol == setup.service._symbol(ids[0]) else 'Active'
    setup.service.runtime_universe.admitted = lambda symbol: symbol != setup.service._symbol(ids[0])
    setup.service.refresh_protection()
    assert len(next(call[2] for call in setup.native.calls if call[0] == 'allocations')) == 20
    assert captured[0][0][0] == ids[0]


def test_paused_target_protection_matches_inactive_quote_pool(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.service.runtime_universe.member_state = lambda symbol: 'Paused' if symbol in {
        setup.service._symbol(ids[0]), setup.service._symbol(ids[1])} else 'Active'
    setup.service.runtime_universe.admitted = lambda symbol: symbol not in {
        setup.service._symbol(ids[0]), setup.service._symbol(ids[1])}
    setup.service.refresh_protection()
    assert len(next(call[2] for call in setup.native.calls if call[0] == 'allocations')) == 20
    assert captured


def test_refresh_excludes_unready_flat_native_model(setup):
    captured = capture_budget(setup)
    ids = setup.service.instrument_ids
    setup.strategy.target_reduction_instrument = ids[0]
    setup.service._observations[ids[-1]]['status'] = 'PENDING_VOLATILITY'
    assert setup.service.refresh_protection() is True
    allocation = next(call for call in setup.native.calls if call[0] == 'allocations')
    assert Decimal(allocation[1]) == Decimal('9500')
    assert allocation[2] == ['0.1'] * 19
    assert captured[0][0][:3] == (ids[0], '500', setup.service.account_id)
    assert len(captured) == 1


def test_riskparity_native_equity_cap_preserves_allocator_output(setup):
    setup.native.netting_allocations = lambda capital, sigmas: ['2000'] * len(sigmas)
    setup.service.quote(setup.request())
    checks = [call[1] for call in setup.native.calls if call[0] == 'check']
    assert checks and all(Decimal(call[0]) == 15 for call in checks)
    assert all(Decimal(call[1]) == 1500 for call in checks)
    quantity = next(call[1] for call in setup.native.calls if call[0] == 'quantity')
    assert quantity['allocation'] == '2000'
    assert setup.service.risk_limit_status['RiskParity'] == 'PER_SYMBOL_POSITION_EQUITY_FRACTION'
