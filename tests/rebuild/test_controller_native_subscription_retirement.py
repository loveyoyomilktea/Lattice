"""Caller boundary tests: real Rust universe, injected NT mailboxes; no venue proof."""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from nautilus_trader.model import InstrumentId

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('controller_native_subscription', ROOT / 'strategies/universe_controller.py')
controller_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controller_module)
spec = importlib.util.spec_from_file_location('lattice_py', ROOT / 'target/release/lattice_py.so')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
IID = 'BTCUSDT-PERP.BINANCE'


def controller(state='Paused'):
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=1,
        members=[('BTCUSDT', state, 1, 1)]))
    c = controller_module.UniverseController(owner)
    c._restore_status = 'PRESENT'
    calls = []
    def validate_static_manifest(ids):
        if tuple(ids) != (InstrumentId.from_str(IID),):
            raise ValueError('static scope mismatch')
    c.strategy = SimpleNamespace(strategy_id='S', account_id='BINANCE-001',
        instrument_ids=(InstrumentId.from_str(IID),),
        validate_static_manifest=validate_static_manifest,
        subscribe_mark_prices=lambda iid: None, subscribe_index_prices=lambda iid: None,
        subscribe_funding_rates=lambda iid: None,
        unsubscribe_mark_prices=lambda iid: None, unsubscribe_index_prices=lambda iid: None,
        unsubscribe_funding_rates=lambda iid: None,
        subscribe_quotes=lambda iid: calls.append(('quotes', str(iid))),
        subscribe_trades=lambda iid: calls.append(('trades', str(iid))),
        subscribe_book_deltas=lambda iid, *args, **kwargs: calls.append(('book', str(iid))),
        unsubscribe_quotes=lambda iid: calls.append(('unquotes', str(iid))),
        unsubscribe_trades=lambda iid: calls.append(('untrades', str(iid))),
        unsubscribe_book_deltas=lambda iid: calls.append(('unbook', str(iid))))
    c._subscription_ids = set()
    c.cache = SimpleNamespace(instrument=lambda iid: SimpleNamespace(id=iid),
        orders_open=lambda **kwargs: [], orders_inflight=lambda **kwargs: [], positions_open=lambda **kwargs: [])
    c.checkpoint = SimpleNamespace(pending=None, confirmed_version=1)
    scope = dict(scope_mode='Explicit', ids=[IID], version=3, session='native-session')
    c.native_handle = SimpleNamespace(reconciliation_scope_snapshot=lambda: copy.deepcopy(scope),
        reconciliation_receipts=lambda: {'BINANCE': {'account_id': 'BINANCE-001'}},
        request_entry_preflight=lambda version: calls.append(('preflight', version)) or 7)
    return c, scope, calls


def operation(action='resume'):
    return dict(command=dict(symbol='BTCUSDT', action=action, operation_id=action + '-1'),
        receipt=dict(status='ACCEPTED'))


def test_prepare_registers_auxiliary_subscriptions_then_requests_preflight_without_business_epoch():
    c, _, calls = controller()
    op = operation()
    c._prepare(op)
    assert op['receipt']['status'] == 'RECONCILING'
    assert calls == [('preflight', 3)]
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert not c.ready('BTCUSDT')
    assert 'native_prepared' not in op
    assert op['expected']['membership_epoch'] == 1
    c._prepare(operation())
    assert sum(kind == 'book' for kind, _ in calls) == 0


@pytest.mark.parametrize('fault', ['metadata', 'clients', 'account'])
def test_registration_cannot_manufacture_metadata_or_execution_identity(fault):
    c, _, calls = controller()
    if fault == 'metadata':
        c.cache.instrument = lambda iid: None
    elif fault == 'clients':
        c.native_handle.reconciliation_receipts = lambda: {}
    else:
        c.native_handle.reconciliation_receipts = lambda: {'BINANCE': {'account_id': 'OTHER'}}
    op = operation()
    c._prepare(op)
    assert op['receipt']['status'] == 'BLOCKED'
    assert not any(kind == 'preflight' for kind, _ in calls)
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'


def test_retirement_uses_three_argument_native_api_and_no_prepared_receipt():
    c, scope, calls = controller('Draining')
    c._subscription_ids = set(c.strategy.instrument_ids)
    c.native_handle.request_reconciliation_scope_retirement = lambda ids, version, operation_id: calls.append((ids, version, operation_id))
    op = operation('remove')
    c._begin_retirement(op)
    assert op['receipt']['status'] == 'RETIRING'
    assert calls == [('unquotes', IID), ('untrades', IID), ('unbook', IID), ([], 3, 'remove-1:retire')]
    receipt = dict(operation_id='remove-1:retire', session=scope['session'], scope_version=3,
        ids=[], targets=[IID], status='Applied', remaining_barriers=[], remote_receipts={
            'BINANCE': dict(client_id='BINANCE', account_id='BINANCE-001', clean=True,
                coverage_complete=True, reports_complete=True, native_query_source='native', queried_instruments=[IID])})
    c.native_handle.reconciliation_scope_retirement_receipt = lambda _: receipt
    scope.update(ids=[], version=4)
    c._persist = lambda: calls.append(('checkpoint', 4))
    c._poll_retirement(op)
    assert c.runtime_universe.member_state('BTCUSDT') == 'Removed'
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert op['receipt']['native_retirement'] is receipt


@pytest.mark.parametrize('fault', ['session', 'version', 'targets', 'scope', 'remote', 'foreign_cache', 'epoch'])
def test_retirement_rejects_stale_or_nonzero_native_evidence(fault):
    c, scope, _ = controller('Draining')
    c.native_handle.request_reconciliation_scope_retirement = lambda ids, version, operation_id: None
    op = operation('remove')
    c._begin_retirement(op)
    receipt = dict(operation_id='remove-1:retire', session=scope['session'], scope_version=3,
        ids=[], targets=[IID], status='Applied', remaining_barriers=[], remote_receipts={
            'BINANCE': dict(client_id='BINANCE', account_id='BINANCE-001', clean=True,
                coverage_complete=True, reports_complete=True, native_query_source='native', queried_instruments=[IID])})
    c.native_handle.reconciliation_scope_retirement_receipt = lambda _: receipt
    scope.update(ids=[], version=4)
    if fault == 'session':
        receipt['session'] = 'stale'
    elif fault == 'version':
        receipt['scope_version'] = 2
    elif fault == 'targets':
        receipt['targets'] = []
    elif fault == 'scope':
        scope['ids'] = [IID]
    elif fault == 'remote':
        receipt['remote_receipts']['BINANCE']['clean'] = False
    elif fault == 'epoch':
        op['epoch'] = 999
    else:
        c.cache.orders_inflight = lambda **kwargs: [object()] if 'strategy_id' not in kwargs else []
    if fault in {'session', 'version', 'targets', 'scope'}:
        with pytest.raises(ValueError):
            c._poll_retirement(op)
    else:
        c._poll_retirement(op)
        assert op['receipt']['status'] == 'BLOCKED'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Draining'


@pytest.mark.parametrize('fault', ['missing', 'false', 'account'])
def test_clean_preflight_without_native_execution_metadata_cannot_activate(fault):
    c, scope, _ = controller()
    op = operation()
    c._prepare(op)
    query = dict(schema_version=2, phase='PRE_ENTRY', request_id=7, session=scope['session'],
        scope_version=3, scope_mode='Explicit', clean=True, received=True, reports_complete=True,
        coverage_complete=True, expected_instruments=[IID], account_id='BINANCE-001')
    if fault != 'missing':
        query['instrument_commission_readiness'] = {IID: fault != 'false'}
        query['instrument_commission_metadata'] = {IID: {'account_id': 'OTHER' if fault == 'account' else 'BINANCE-001'}}
    c.native_handle.entry_preflight_receipts = lambda: {'BINANCE': query}
    c._persist = lambda: None
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'BLOCKED'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'


def test_started_strategy_owns_subscription_registration_without_controller_duplicates():
    c, _, calls = controller()
    c.strategy._subscriptions_started = True
    c.strategy._subscribed = set()
    c._prepare(operation())
    assert [kind for kind, _ in calls].count('book') == 0


def test_prepare_preserves_auxiliary_native_market_streams():
    c, _, calls = controller()
    c.strategy.subscribe_mark_prices = lambda iid: calls.append(('mark', str(iid)))
    c.strategy.subscribe_index_prices = lambda iid: calls.append(('index', str(iid)))
    c.strategy.subscribe_funding_rates = lambda iid: calls.append(('funding', str(iid)))
    c._prepare(operation())
    assert {kind for kind, iid in calls if iid == IID} == {'mark', 'index', 'funding'}
    c._prepare(operation())
    assert [kind for kind, _ in calls].count('mark') == 1
    c.runtime_universe.begin_drain('BTCUSDT')
    c.native_handle.request_reconciliation_scope_retirement = lambda ids, version, operation_id: None
    c.strategy.unsubscribe_mark_prices = lambda iid: calls.append(('unmark', str(iid)))
    c.strategy.unsubscribe_index_prices = lambda iid: calls.append(('unindex', str(iid)))
    c.strategy.unsubscribe_funding_rates = lambda iid: calls.append(('unfunding', str(iid)))
    c._begin_retirement(operation('remove'))
    assert {'unmark', 'unindex', 'unfunding'} <= {kind for kind, _ in calls}


def test_fresh_native_preflight_metadata_permits_existing_resume_checkpoint_path():
    c, scope, _ = controller()
    op = operation()
    c._prepare(op)
    query = dict(schema_version=2, phase='PRE_ENTRY', request_id=7, session=scope['session'],
        scope_version=3, scope_mode='Explicit', clean=True, received=True, reports_complete=True,
        coverage_complete=True, expected_instruments=[IID], account_id='BINANCE-001',
        instrument_commission_readiness={IID: True},
        instrument_commission_metadata={IID: {'account_id': 'BINANCE-001'}})
    c.native_handle.entry_preflight_receipts = lambda: {'BINANCE': query}
    persisted = []
    c._persist = lambda: persisted.append(True)
    c._poll_reconciliation(op)
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert persisted == [True]
    assert not c.ready('BTCUSDT')
