"""Local native-owner regressions; no venue/Redis or substitute membership owner."""
import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
# Load this isolated controller without importing the NT-dependent package facade.
import sys
controller_spec = importlib.util.spec_from_file_location('universe_controller_under_test', ROOT / 'strategies/universe_controller.py')
controller_module = importlib.util.module_from_spec(controller_spec)
controller_spec.loader.exec_module(controller_module)
sys.modules['strategies.universe_controller'] = controller_module
spec = importlib.util.spec_from_file_location('lattice_py', ROOT / 'target/release/lattice_py.so')
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


def test_controller_has_start_progress_and_checkpoint_gate():
    from strategies.universe_controller import UniverseController, initialize_runtime_universe
    owner = initialize_runtime_universe(native, ['BTCUSDT'])
    controller = UniverseController(owner)
    assert callable(getattr(controller, 'start', None))
    assert callable(getattr(controller, 'progress', None))
    assert callable(getattr(controller, 'ready', None))
    assert controller.ready('BTCUSDT') is False


def test_startup_is_paused_actual_rust_owner():
    from strategies.universe_controller import initialize_runtime_universe
    owner = initialize_runtime_universe(native, ['BTCUSDT', 'ETHUSDT'])
    assert owner.active_symbols() == []
    assert owner.snapshot()['members'] == []  # startup read precedes preload
    with pytest.raises(ValueError):
        initialize_runtime_universe(native, ['BTCUSDT'], ['BTCUSDT'])


def test_restore_uses_existing_native_recovery_contract():
    from strategies.universe_controller import restore_runtime_universe_manifest
    original = native.RuntimeUniverse(['BTCUSDT'])
    snapshot = original.snapshot()
    manifest = {'schema': 'HOT_UNIVERSE_V1', 'strategy_id': 'LATTICE-ORDER-001',
                'universe_version': snapshot['universe_version'], 'members': {
                    s: dict(state=state, member_epoch=e, member_version=v)
                    for s, state, e, v in snapshot['members']}}
    owner, origins = restore_runtime_universe_manifest(native, manifest, ['BTCUSDT'])
    assert owner.member_state('BTCUSDT') == 'Recovery'
    assert not owner.admitted('BTCUSDT')
    assert origins['BTCUSDT']['state'] == 'Active'


def test_exact_manifest_identity_and_backend_version():
    from strategies.universe_controller import decode_runtime_universe_manifest, runtime_universe_manifest_payload
    payload = runtime_universe_manifest_payload('S', 2, {})
    assert decode_runtime_universe_manifest('S', 2, payload)['universe_version'] == 2
    with pytest.raises(ValueError):
        decode_runtime_universe_manifest('S', 3, payload)
    with pytest.raises(ValueError):
        decode_runtime_universe_manifest('OTHER', 2, payload)


def test_loaded_native_contract_has_no_public_membership_commit():
    from nautilus_trader.live import LiveNodeHandle
    assert not hasattr(LiveNodeHandle, 'request_membership_prepare')
    assert not hasattr(LiveNodeHandle, 'request_membership_fence')
    assert not hasattr(LiveNodeHandle, 'request_membership_commit')


def test_native_cache_checkpoint_without_backend_never_confirms():
    pytest.importorskip('nautilus_trader', reason='native NT artifact unavailable')
    from nautilus_trader.common import Cache
    from strategies.universe_controller import CacheProtectionCheckpoint
    checkpoint = CacheProtectionCheckpoint(Cache(), 'S')
    with pytest.raises(ValueError):
        checkpoint.request_write(1, runtime_payload=b'{}')
    assert checkpoint.confirmed_version is None


def test_controller_auxiliary_registration_preserved_without_duplicate_leases():
    owner = native.RuntimeUniverse(['BTCUSDT'])
    owner.pause('BTCUSDT')
    c = caller_controller(owner)
    c._sync_members(subscribe=True)
    c._sync_members(subscribe=True)
    calls = c.subscription_calls
    assert {row[0] for row in calls} == {'mark_prices', 'index_prices', 'funding_rates'}
    assert len(calls) == 3
    assert {row[1] for row in calls} == {'BTCUSDT-PERP.BINANCE'}
    assert all(row[2:] == ((), {}) for row in calls)
    assert owner.member_state('BTCUSDT') == 'Paused'
    assert not c.ready('BTCUSDT')


def test_command_validator_does_not_reintroduce_leverage():
    from strategies.universe_controller import validate_runtime_universe_command
    with pytest.raises(ValueError):
        validate_runtime_universe_command({'schema_version': 'HOT_UNIVERSE_V1', 'action': 'set_leverage',
                                          'operation_id': 'x', 'symbol': 'BTCUSDT', 'leverage': '2'})


def test_controller_registers_same_native_node_and_never_false_activates():
    pytest.importorskip('nautilus_trader', reason='native NT artifact unavailable')
    from nautilus_trader.live import LiveNode
    from nautilus_trader.common import Environment
    from nautilus_trader.model import TraderId
    from strategies.l2_inventory_mm import L2InventoryMM
    from strategies.universe_controller import UniverseController, initialize_runtime_universe
    owner = initialize_runtime_universe(native, ['BTCUSDT'])
    controller = UniverseController(owner)
    strategy = L2InventoryMM(['BTCUSDT-PERP.BINANCE'], owner, None, controller=controller)
    node = LiveNode.builder('LOCAL-CONTROL', TraderId.from_str('CONTROL-001'), Environment.SANDBOX).build()
    try:
        controller.bind(strategy, node)
        assert controller._bound_environment == Environment.SANDBOX
        assert controller.strategy is strategy
        assert controller.runtime_universe is strategy.runtime_universe
        assert controller.checkpoint.cache is controller.cache
        with pytest.raises(RuntimeError, match='startup restore'):
            controller.runtime_universe_command({'schema_version':'HOT_UNIVERSE_V1', 'action':'add',
                'operation_id':'add-1', 'symbol':'ETHUSDT', 'base_qty':'1',
                'expected_universe_version':owner.universe_version()})
        assert owner.active_symbols() == []
        assert owner.snapshot()['members'] == []
        with pytest.raises(RuntimeError, match='already bound'):
            controller.bind(strategy, node)
    finally:
        node.dispose()


class CheckpointBoundary:
    """Explicit caller-only mailbox; NOT Redis/native Cache evidence."""
    def __init__(self, manifest=None):
        self.manifest = manifest
        self.pending = None
        self.confirmed_version = None
        self.writes = []

    def request_restore(self):
        return 'read-1'

    def poll_restore(self):
        if self.manifest is None:
            return 'MISSING', None
        self.confirmed_version = self.manifest['universe_version']
        return 'PRESENT', self.manifest

    def request_write(self, version, *, runtime_payload):
        self.pending = (version, runtime_payload)
        self.writes.append(self.pending)
        return 'write-1'

    def poll_write(self):
        self.confirmed_version = self.pending[0]
        self.pending = None
        return dict(status='CONFIRMED', backend_confirmed=True)


def test_static_strategy_bind_and_delayed_restore_do_not_require_dynamic_sync():
    from strategies.netting_service import NettingService
    from strategies.l2_inventory_mm import L2InventoryMM
    from nautilus_trader.live import LiveNode
    from nautilus_trader.common import Environment
    from nautilus_trader.model import InstrumentId, TraderId

    owner = controller_module.initialize_runtime_universe(native, ['BTCUSDT'])
    controller = controller_module.UniverseController(owner)
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    service = NettingService(native, account_id='BINANCE-001', instrument_ids=[iid],
                             runtime_universe=owner)
    strategy = L2InventoryMM([iid], owner, service, controller=controller)
    node = LiveNode.builder('LOCAL-STATIC', TraderId.from_str('STATIC-001'), Environment.SANDBOX).build()
    try:
        controller.bind(strategy, node)
        controller.checkpoint = CheckpointBoundary()
        controller.checkpoint.poll_restore = lambda: ('PENDING', None)
        strategy.on_start()
        assert controller._restore_status == 'PENDING'
        assert not controller.ready('BTCUSDT')
        controller.checkpoint.poll_restore = lambda: ('MISSING', None)
        controller.progress()
        assert owner.member_state('BTCUSDT') == 'Paused'
        assert not controller.ready('BTCUSDT')
        assert strategy.instrument_ids == (iid,)
        assert strategy._subscribed == {iid}
        assert controller.checkpoint.writes == []
    finally:
        node.dispose()


def caller_controller(owner, manifest=None):
    from types import SimpleNamespace
    from strategies.universe_controller import UniverseController
    controller = UniverseController(owner)
    controller.subscription_calls = []
    from nautilus_trader.model import InstrumentId
    symbols = [row[0] for row in owner.snapshot()['members'] if row[1] != 'Removed']
    ids = tuple(InstrumentId.from_str(symbol + '-PERP.BINANCE') for symbol in (symbols or ['BTCUSDT']))
    controller.strategy = SimpleNamespace(strategy_id='S', instrument_ids=ids)
    def validate_static_manifest(instrument_ids):
        if tuple(InstrumentId.from_str(str(iid)) for iid in instrument_ids) != controller.strategy.instrument_ids:
            raise RuntimeError('static scope changes require safe stop and process restart')
        return True
    controller.strategy.validate_static_manifest = validate_static_manifest
    for stream in ('quotes', 'trades', 'book_deltas', 'mark_prices', 'index_prices', 'funding_rates'):
        def subscribe(iid, *args, _stream=stream, **kwargs):
            controller.subscription_calls.append((_stream, str(iid), args, kwargs))
        setattr(controller.strategy, 'subscribe_' + stream, subscribe)
        setattr(controller.strategy, 'unsubscribe_' + stream, lambda iid: None)
    controller.cache = SimpleNamespace(instrument=lambda iid: SimpleNamespace(id=iid),
                                       orders_open=lambda **_: [], orders_inflight=lambda **_: [],
                                       positions_open=lambda **_: [])
    controller.preload_symbols = ['BTCUSDT']
    controller.checkpoint = CheckpointBoundary(manifest)
    return controller


def command(controller, action, operation_id):
    return controller.runtime_universe_command(dict(schema_version='HOT_UNIVERSE_V1',
        action=action, operation_id=operation_id, symbol='BTCUSDT',
        expected_universe_version=controller.runtime_universe.universe_version()))


def test_restore_rejects_outside_static_universe_before_mutating_owner():
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    manifest = dict(schema='HOT_UNIVERSE_V1', strategy_id='S', universe_version=1,
                    members={'ETHUSDT': dict(state='Paused', member_epoch=1, member_version=1, base_qty='1')})
    controller = caller_controller(owner, manifest)
    before = owner.snapshot()
    with pytest.raises(RuntimeError, match='static scope changes'):
        controller.start()
    assert controller.runtime_universe is owner
    assert owner.snapshot() == before
    assert not controller.ready('BTCUSDT')
    assert controller.checkpoint.writes == []



def test_start_missing_is_paused_and_does_not_write_or_replace_owner():
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    controller = caller_controller(owner)
    assert controller.start()['status'] == 'MISSING'
    assert controller.runtime_universe is owner
    assert owner.member_state('BTCUSDT') == 'Paused'
    assert controller.checkpoint.writes == []
    assert not controller.ready('BTCUSDT')


def test_start_present_restores_same_native_owner_and_denies_previous_active():
    source = native.RuntimeUniverse(['BTCUSDT'])
    manifest = dict(schema='HOT_UNIVERSE_V1', strategy_id='S',
        universe_version=source.universe_version(), members={'BTCUSDT':
            dict(state='Active', member_epoch=1, member_version=1)}, inflight_operation_ids=['old-1'])
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    controller = caller_controller(owner, manifest)
    assert controller.start()['status'] == 'PRESENT'
    assert controller.runtime_universe is owner
    assert owner.member_state('BTCUSDT') == 'Recovery'
    assert not controller.ready('BTCUSDT')
    assert controller.restored_operation_ids == ('old-1',)
    assert controller.checkpoint.writes == []


def test_pause_drain_status_persist_same_owner_and_remove_does_not_accept_bool():
    import json
    owner = native.RuntimeUniverse(['BTCUSDT'])
    owner.pause('BTCUSDT')
    controller = caller_controller(owner)
    controller.start()
    first = command(controller, 'pause', 'pause-1')
    assert first['status'] == 'CHECKPOINT_PENDING'
    assert owner.member_state('BTCUSDT') == 'Paused'
    payload = json.loads(controller.checkpoint.writes[-1][1])
    assert payload['members']['BTCUSDT']['state'] == 'Paused'
    assert payload['inflight_operation_ids'] == ['pause-1']
    controller.progress()
    status = controller.runtime_universe_command(dict(schema_version='HOT_UNIVERSE_V1',
        action='status', operation_id='pause-1'))
    assert status['status'] == 'COMPLETED'
    drained = command(controller, 'drain', 'drain-1')
    assert drained['status'] == 'CHECKPOINT_PENDING'
    assert owner.member_state('BTCUSDT') == 'Draining'
    controller.progress()
    removed = command(controller, 'remove', 'remove-1')
    assert removed['status'] == 'BLOCKED'
    assert 'blocked_reason' in removed
    assert owner.member_state('BTCUSDT') == 'Draining'
    assert controller.runtime_universe is owner


@pytest.mark.parametrize('restored', [False, True])
def test_pending_restore_does_not_query_native_membership(restored):
    """Real registered Strategy callback/service/Rust owner; no venue clients."""
    from strategies.netting_service import NettingService
    from strategies.l2_inventory_mm import L2InventoryMM
    from nautilus_trader.live import LiveNode
    from nautilus_trader.common import Environment
    from nautilus_trader.model import InstrumentId, TraderId
    owner = controller_module.initialize_runtime_universe(native, ['BTCUSDT'])
    c = controller_module.UniverseController(owner)
    ids = [InstrumentId.from_str('BTCUSDT-PERP.BINANCE')]
    service = NettingService(native, account_id='BINANCE-001',
        instrument_ids=ids, runtime_universe=owner)
    strategy = L2InventoryMM(ids, owner, service, controller=c)
    node = LiveNode.builder('LOCAL-START', TraderId.from_str('START-001'), Environment.SANDBOX).build()
    try:
        c.bind(strategy, node)
        c.checkpoint = CheckpointBoundary()
        c.checkpoint.poll_restore = lambda: ('PENDING', None)
        # The exact callback that failed in the canonical run, not offline sync.
        strategy.on_start()
        assert c._restore_status == 'PENDING'
        assert owner.snapshot()['members'] == []
        assert not c.ready('BTCUSDT')
        assert c.checkpoint.writes == []
        manifest = dict(schema='HOT_UNIVERSE_V1', strategy_id=str(strategy.strategy_id),
            universe_version=1, members={'BTCUSDT': dict(state='Active', member_epoch=1, member_version=1)})
        c.checkpoint.poll_restore = lambda: ('PRESENT', manifest) if restored else ('MISSING', None)
        c.progress()
        assert strategy.runtime_universe is owner
        assert owner.member_state('BTCUSDT') == ('Recovery' if restored else 'Paused')
        assert not c.ready('BTCUSDT')
        assert strategy._subscribed == set(ids)
        assert c.checkpoint.writes == []
    finally:
        node.dispose()


def test_ready_unknown_symbol_is_closed_with_actual_native_owner():
    owner = native.RuntimeUniverse(['BTCUSDT'])
    c = caller_controller(owner)
    c._restore_status = 'PRESENT'
    c.checkpoint.confirmed_version = owner.universe_version()
    # Native membership lookup really raises; never fake UnknownInstrument.
    with pytest.raises(ValueError, match='UnknownInstrument'):
        owner.member_state('ETHUSDT')
    assert c.ready('ETHUSDT') is False


def test_ready_is_checkpoint_receipt_not_second_membership_state():
    owner = native.RuntimeUniverse(['BTCUSDT'])
    controller = caller_controller(owner)
    controller._restore_status = 'PRESENT'
    assert not controller.ready('BTCUSDT')
    controller.checkpoint.confirmed_version = owner.universe_version()
    assert controller.ready('BTCUSDT')
    controller.checkpoint.pending = (2, b'candidate')
    assert not controller.ready('BTCUSDT')
    controller.checkpoint.pending = None
    owner.pause('BTCUSDT')
    assert not controller.ready('BTCUSDT')


def test_persistence_ready_requires_checkpoint_and_inactive_proof():
    owner = native.RuntimeUniverse(['BTCUSDT'])
    controller = caller_controller(owner)
    controller.checkpoint.confirmed_version = owner.universe_version()
    assert not controller.persistence_ready()
    controller._restore_status = 'PENDING'
    assert not controller.persistence_ready()
    controller._restore_status = 'PRESENT'
    assert controller.persistence_ready()
    controller.checkpoint.pending = {'version': owner.universe_version()}
    assert not controller.persistence_ready()
    controller.checkpoint.pending = None
    owner.pause('BTCUSDT')
    assert not controller.persistence_ready()
    controller.checkpoint.confirmed_version = owner.universe_version()
    assert not controller.persistence_ready()
    assert not controller.ready('BTCUSDT')


def test_inactive_missing_proof_does_not_block_active_admission():
    owner = native.RuntimeUniverse(['BTCUSDT', 'ETHUSDT'])
    owner.pause('ETHUSDT')
    c = caller_controller(owner)
    c._restore_status = 'PRESENT'
    c.checkpoint.confirmed_version = owner.universe_version()
    assert not c.persistence_ready()
    assert c.ready('BTCUSDT')


def test_restored_inactive_cannot_submit_without_native_reconciliation():
    c, _, _ = prepare_boundary('Recovery')
    c.checkpoint.confirmed_version = c.runtime_universe.universe_version()
    assert not c.persistence_ready()


@pytest.mark.parametrize('fault', [None, 'session', 'account', 'instrument', 'client', 'coverage', 'position'])
def test_restored_inactive_requires_bound_native_startup_receipt(fault):
    from types import SimpleNamespace
    c, scope, _ = prepare_boundary('Recovery')
    c.checkpoint.confirmed_version = c.runtime_universe.universe_version()
    iid = scope['ids'][0]
    position = SimpleNamespace(strategy_id='S', account_id='BINANCE-001', signed_qty=2)
    c.cache.positions_open = lambda **_: [position]
    row = dict(phase='STARTUP', status='COMPLETE', session=scope['session'],
        scope_version=scope['version'], scope_mode='Explicit', client_id='BINANCE',
        account_id='BINANCE-001', received=True, reports_complete=True, coverage_complete=True,
        native_query_source='native', expected_instruments=[iid], queried_instruments=[iid],
        requested_at_ns=1, received_at_ns=2, clean=False,
        per_instrument={iid: dict(covered=True, query_error=None, order_reports=[],
            position_reports=[dict(signed_decimal_qty='2')])})
    if fault == 'session': row['session'] = 'old'
    if fault == 'account': row['account_id'] = 'OTHER'
    if fault == 'instrument': row['expected_instruments'] = ['OTHER']
    if fault == 'client': row['client_id'] = 'OTHER'
    if fault == 'coverage': row['coverage_complete'] = False
    if fault == 'position': row['per_instrument'][iid]['position_reports'][0]['signed_decimal_qty'] = '3'
    c.native_handle.reconciliation_receipts = lambda: {'BINANCE': row}
    assert c.persistence_ready() is (fault is None)


def prepare_boundary(state='Paused', execution_client='BINANCE'):
    """Actual Rust owner; explicit local NT query/transport boundary injection."""
    from types import SimpleNamespace
    import copy
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=1,
        members=[('BTCUSDT', state, 1, 1)]))
    if state == 'Warming':
        # Restoring Warming intentionally yields Recovery; exercise real hot-add instead.
        owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
        owner.add_cold('BTCUSDT')
        owner.set_warming('BTCUSDT')
    c = caller_controller(owner)
    c._started, c._restore_status = True, 'PRESENT'
    c.strategy.account_id = 'BINANCE-001'
    scope = dict(scope_mode='Explicit', ids=['BTCUSDT-PERP.BINANCE'], version=1, session='session-1')
    c.native_handle = SimpleNamespace(reconciliation_scope_snapshot=lambda: copy.deepcopy(scope),
        reconciliation_receipts=lambda: {execution_client: {'account_id': 'BINANCE-001'}},
        request_entry_preflight=lambda version: 7, entry_preflight_receipts=lambda: {})
    op = dict(command=dict(action='resume', symbol='BTCUSDT', operation_id='resume-1'),
              receipt=dict(status='ACCEPTED'))
    c.runtime_operations['resume-1'] = op
    return c, scope, op


def clean_preflight(scope):
    iid = scope['ids'][0]
    return dict(schema_version=2, phase='PRE_ENTRY', request_id=7, session=scope['session'],
        scope_version=scope['version'], scope_mode='Explicit', clean=True, received=True,
        reports_complete=True, coverage_complete=True, expected_instruments=scope['ids'],
        account_id='BINANCE-001', instrument_commission_readiness={iid: True},
        instrument_commission_metadata={iid: {'account_id': 'BINANCE-001'}})


@pytest.mark.parametrize('reported', [
    ['BTCUSDT-PERP.BINANCE'],
    ['BTCUSDT-PERP.BINANCE', 'ETHUSDT-PERP.BINANCE', 'XRPUSDT-PERP.BINANCE'],
    ['BTCUSDT-PERP.BINANCE', 'BTCUSDT-PERP.BINANCE'],
    'BTCUSDT-PERP.BINANCE', None,
])
def test_preflight_rejects_nonexact_instrument_scope(reported):
    c, scope, op = prepare_boundary()
    scope['ids'].append('ETHUSDT-PERP.BINANCE')
    row = clean_preflight(scope)
    row['expected_instruments'] = reported
    c.native_handle.entry_preflight_receipts = lambda: {'BINANCE': row}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['blocked_reason'] == 'NATIVE_RECONCILIATION_NOT_CLEAN'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert not c.checkpoint.writes


def test_preflight_accepts_reordered_exact_instrument_scope():
    c, scope, op = prepare_boundary()
    scope['ids'].append('ETHUSDT-PERP.BINANCE')
    row = clean_preflight(scope)
    row['expected_instruments'] = list(reversed(scope['ids']))
    c.native_handle.entry_preflight_receipts = lambda: {'BINANCE': row}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'


def test_sandbox_missing_metadata_retries_native_preflight_with_original_deadline():
    from nautilus_trader.common import Environment
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    c.cache.instrument = lambda iid: SimpleNamespace(id=iid, maker_fee='0.001', taker_fee='0.002')
    queries = []
    c.native_handle.request_entry_preflight = lambda version: queries.append(version) or (6 + len(queries))
    row = clean_preflight(scope)
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': row}
    c._prepare(op)
    deadline = op['deadline']
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'RECONCILING'
    assert queries == [1, 1]
    assert op['deadline'] == deadline
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    iid = scope['ids'][0]
    row.update(request_id=8, requested_at_ns=100, observed_at_ns=120,
               instrument_simulated_metadata={iid: dict(source='SANDBOX_SIMULATED',
                   account_id='BINANCE-001', instrument_id=iid, fee_model='MakerTakerFeeModel',
                   maker_rate='0.001', taker_rate='0.002', observed_at_ns=110,
                   production_authenticated=False, session_id='native-session')})
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'


@pytest.mark.parametrize('fault', ['expired', 'scope', 'session', 'request', 'cache', 'unclean', 'malformed'])
def test_sandbox_metadata_wait_fails_closed_on_boundary(fault):
    from nautilus_trader.common import Environment
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    queries = []
    c.native_handle.request_entry_preflight = lambda version: queries.append(version) or (6 + len(queries))
    row = clean_preflight(scope)
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': row}
    c._prepare(op)
    if fault == 'expired': op['deadline'] = 0
    elif fault == 'scope': scope['version'] += 1
    elif fault == 'session': row['session'] = 'other'
    elif fault == 'request': row['request_id'] = 99
    elif fault == 'cache': c.cache.instrument = lambda iid: None
    elif fault == 'unclean': row['clean'] = False
    elif fault == 'malformed': row['instrument_simulated_metadata'] = {scope['ids'][0]: {}}
    c._poll_reconciliation(op)
    assert queries == [1]
    assert op['receipt']['status'] == ('RECONCILING' if fault == 'request' else 'BLOCKED')
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert not c.checkpoint.writes


def test_sandbox_metadata_retry_does_not_issue_after_deadline(monkeypatch):
    import time
    from nautilus_trader.common import Environment
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    queries = []
    c.native_handle.request_entry_preflight = lambda version: queries.append(version) or 7
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': clean_preflight(scope)}
    times = iter([100.0, 109.0, 110.0])
    monkeypatch.setattr(time, 'monotonic', lambda: next(times))
    c._prepare(op)
    c._poll_reconciliation(op)
    assert queries == [1]
    assert op['receipt']['blocked_reason'] == 'NATIVE_PREPARATION_EXPIRED'


def test_sandbox_accepts_native_static_simulated_metadata_without_commission():
    from nautilus_trader.common import Environment
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    c.cache.instrument = lambda iid: SimpleNamespace(id=iid, maker_fee='0.001', taker_fee='0.002')
    query = clean_preflight(scope)
    iid = scope['ids'][0]
    query.pop('instrument_commission_metadata')
    query.pop('instrument_commission_readiness')
    query.update(requested_at_ns=100, observed_at_ns=120,
                 instrument_simulated_metadata={iid: dict(source='SANDBOX_SIMULATED',
                    account_id='BINANCE-001', instrument_id=iid, fee_model='MakerTakerFeeModel',
                    maker_rate='0.001', taker_rate='0.002', observed_at_ns=110,
                    production_authenticated=False, session_id='native-session')})
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': query}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'


@pytest.mark.parametrize('fault', ['none', 'nan', 'negative', 'huge', 'cache', 'model',
                                   'session', 'request', 'receipt', 'generation',
                                   'missing_receipt', 'missing_generation', 'production'])
def test_sandbox_metadata_requires_bound_native_proof(fault):
    from nautilus_trader.common import Environment
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    c.cache.instrument = lambda iid: SimpleNamespace(id=iid, maker_fee='0.001', taker_fee='0.002')
    iid = scope['ids'][0]
    metadata = dict(source='SANDBOX_SIMULATED', account_id='BINANCE-001', instrument_id=iid,
                    fee_model='MakerTakerFeeModel', maker_rate='0.001', taker_rate='0.002',
                    observed_at_ns=110, production_authenticated=False, session_id='native-session',
                    receipt_id='native-receipt', metadata_generation=1)
    if fault == 'nan': metadata['maker_rate'] = 'NaN'
    elif fault == 'negative': metadata['maker_rate'] = '-0.1'
    elif fault == 'huge': metadata['taker_rate'] = 'Infinity'
    elif fault == 'cache': metadata['maker_rate'] = '0.003'
    elif fault == 'model': metadata['fee_model'] = 'SIMULATED'
    elif fault == 'receipt': metadata['receipt_id'] = ''
    elif fault == 'generation': metadata['metadata_generation'] = True
    elif fault == 'missing_receipt': del metadata['receipt_id']
    elif fault == 'missing_generation': del metadata['metadata_generation']
    elif fault == 'production': metadata['production_authenticated'] = True
    row = clean_preflight(scope)
    if fault == 'session': row['session'] = 'old-session'
    elif fault == 'request': row['request_id'] = 6
    row.update(requested_at_ns=100, observed_at_ns=120, instrument_simulated_metadata={iid: metadata})
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': row}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == ('CHECKPOINT_PENDING' if fault == 'none' else
                                       'RECONCILING' if fault == 'request' else 'BLOCKED')


def test_sandbox_rejects_simulated_metadata_without_fee_rates():
    from nautilus_trader.common import Environment
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    iid = scope['ids'][0]
    row = clean_preflight(scope)
    row.update(requested_at_ns=100, observed_at_ns=120,
               instrument_simulated_metadata={iid: dict(source='SANDBOX_SIMULATED',
                   account_id='BINANCE-001', instrument_id=iid,
                   fee_model='SIMULATED', observed_at_ns=110)})
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': row}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'BLOCKED'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'


def test_sandbox_reconciliation_does_not_read_borrowed_node():
    from nautilus_trader.common import Environment
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(execution_client='SANDBOX')

    class BorrowedNode:
        @property
        def environment(self):
            raise RuntimeError('Already mutably borrowed')

    c.node = BorrowedNode()
    c._bound_environment = Environment.SANDBOX
    c.cache.instrument = lambda iid: SimpleNamespace(id=iid, maker_fee='0.001', taker_fee='0.002')
    iid = scope['ids'][0]
    query = clean_preflight(scope)
    query.pop('instrument_commission_metadata')
    query.pop('instrument_commission_readiness')
    query.update(requested_at_ns=100, observed_at_ns=120,
                 instrument_simulated_metadata={iid: dict(source='SANDBOX_SIMULATED',
                    account_id='BINANCE-001', instrument_id=iid, fee_model='MakerTakerFeeModel',
                    maker_rate='0.001', taker_rate='0.002', observed_at_ns=110,
                    production_authenticated=False, session_id='native-session')})
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': query}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'


@pytest.mark.parametrize('fault', ['production', 'unknown_environment', 'source', 'account', 'instrument', 'fee_model', 'time_missing', 'time_before_request', 'time_after_observation', 'time_bool'])
def test_simulated_metadata_rejects_invalid_binding(fault):
    from nautilus_trader.common import Environment
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(execution_client='SANDBOX')
    c._bound_environment = Environment.SANDBOX
    c.cache.instrument = lambda iid: SimpleNamespace(id=iid, maker_fee='0.001', taker_fee='0.002')
    query = clean_preflight(scope)
    iid = scope['ids'][0]
    query.pop('instrument_commission_metadata')
    query.pop('instrument_commission_readiness')
    metadata = dict(source='SANDBOX_SIMULATED', account_id='BINANCE-001', instrument_id=iid,
                    fee_model='MakerTakerFeeModel', observed_at_ns=110,
                    maker_rate='0.001', taker_rate='0.002', production_authenticated=False,
                    session_id='native-session')
    query.update(requested_at_ns=100, observed_at_ns=120, instrument_simulated_metadata={iid: metadata})
    if fault == 'production': c._bound_environment = Environment.LIVE
    elif fault == 'unknown_environment': c._bound_environment = None
    elif fault == 'source': metadata['source'] = 'OTHER'
    elif fault == 'account': metadata['account_id'] = 'OTHER'
    elif fault == 'instrument': metadata['instrument_id'] = 'OTHER'
    elif fault == 'fee_model': metadata['fee_model'] = ''
    elif fault == 'time_missing': del metadata['observed_at_ns']
    elif fault == 'time_before_request': metadata['observed_at_ns'] = 99
    elif fault == 'time_after_observation': metadata['observed_at_ns'] = 121
    elif fault == 'time_bool': metadata['observed_at_ns'] = True
    c.native_handle.entry_preflight_receipts = lambda: {'SANDBOX': query}
    c._prepare(op)
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == 'BLOCKED'
    assert op['receipt']['blocked_reason'] == 'NATIVE_INSTRUMENT_METADATA_UNAVAILABLE'
    assert op['receipt']['metadata_diagnostics']
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert not c.checkpoint.writes


@pytest.mark.parametrize('fault', ['metadata', 'clients', 'account'])
def test_native_registration_rejects_missing_metadata_and_execution_identity(fault):
    c, _, op = prepare_boundary()
    queries = []
    c.native_handle.request_entry_preflight = lambda version: queries.append(version)
    if fault == 'metadata':
        c.cache.instrument = lambda iid: None
    elif fault == 'clients':
        c.native_handle.reconciliation_receipts = lambda: {}
    else:
        c.native_handle.reconciliation_receipts = lambda: {'BINANCE': {'account_id': 'OTHER'}}
    c._prepare(op)
    assert op['receipt']['status'] == 'BLOCKED'
    assert queries == []
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert c.checkpoint.writes == []


@pytest.mark.parametrize('fault', ['pending', 'epoch', 'scope', 'metadata', 'account', 'remote'])
def test_subscription_registration_is_not_snapshot_or_admission_readiness(fault):
    from nautilus_trader.common import Cache
    from nautilus_trader.model import InstrumentId
    c, scope, op = prepare_boundary()
    c._prepare(op)
    assert op['receipt']['status'] == 'RECONCILING'
    assert {row[0] for row in c.subscription_calls} == {'mark_prices', 'index_prices', 'funding_rates'}
    assert len(c.subscription_calls) == 3
    # Registration cannot create a native book or turn a query into remote evidence.
    cache = Cache()
    iid = InstrumentId.from_str(scope['ids'][0])
    assert cache.order_book_snapshot(iid) is None
    query = clean_preflight(scope)
    if fault == 'epoch':
        op['expected']['membership_epoch'] += 1
    elif fault == 'scope':
        scope['session'] = 'other-session'
    elif fault == 'metadata':
        del query['instrument_commission_metadata']
    elif fault == 'account':
        query['account_id'] = 'OTHER'
    elif fault == 'remote':
        query['reports_complete'] = False
    if fault != 'pending':
        c.native_handle.entry_preflight_receipts = lambda: {'BINANCE': query}
    c._poll_reconciliation(op)
    assert op['receipt']['status'] == ('RECONCILING' if fault == 'pending' else 'BLOCKED')
    assert c.runtime_universe.member_state('BTCUSDT') == 'Paused'
    assert not c.runtime_universe.admitted('BTCUSDT')
    assert not c.ready('BTCUSDT')
    assert c.checkpoint.writes == []
    assert cache.order_book_snapshot(iid) is None


@pytest.mark.parametrize('state', ['Paused', 'Warming', 'Recovery'])
@pytest.mark.parametrize('execution_client', ['BINANCE', 'SANDBOX'])
@pytest.mark.parametrize('positioned', [False, True])
def test_native_registration_and_fresh_query_activate_then_checkpoint(state, execution_client, positioned):
    """Real Rust transition and checkpoint gate; mailboxes are local-only evidence."""
    from types import SimpleNamespace
    c, scope, op = prepare_boundary(state, execution_client)
    query = clean_preflight(scope)
    if positioned:
        query['clean'] = False
        query['per_instrument'] = {scope['ids'][0]: dict(covered=True, query_error=None,
            order_reports=[], position_reports=[dict(signed_decimal_qty='2')])}
        position = SimpleNamespace(strategy_id='S', account_id='BINANCE-001', signed_qty=2)
        c.cache.positions_open = lambda **_: [position]
    c.native_handle.entry_preflight_receipts = lambda: {execution_client: query}
    c._prepare(op)
    assert op['receipt']['status'] == 'RECONCILING'
    assert 'native_prepared' not in op
    assert c.runtime_universe.member_state('BTCUSDT') == state
    c.progress()
    assert c.runtime_universe.member_state('BTCUSDT') == 'Active'
    assert op['receipt']['status'] == 'CHECKPOINT_PENDING'
    assert not c.ready('BTCUSDT')
    c.progress()
    assert c.ready('BTCUSDT')
    assert op['receipt']['status'] == 'COMPLETED'


def test_start_auto_resumes_every_preloaded_member_only_after_restore():
    from types import SimpleNamespace
    from nautilus_trader.model import InstrumentId
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    c = caller_controller(owner)
    c.preload_symbols = ['BTCUSDT', 'ETHUSDT']
    c.strategy.instrument_ids = tuple(InstrumentId.from_str(symbol + '-PERP.BINANCE')
                                      for symbol in c.preload_symbols)
    queried = []
    scope = dict(scope_mode='Explicit', ids=['BTCUSDT-PERP.BINANCE', 'ETHUSDT-PERP.BINANCE'],
                 version=1, session='session-1')
    c.native_handle = SimpleNamespace(reconciliation_scope_snapshot=lambda: scope,
        reconciliation_receipts=lambda: {'BINANCE': {'account_id': 'BINANCE-001'}},
        request_entry_preflight=lambda version: queried.append(version) or len(queried),
        entry_preflight_receipts=lambda: {})
    c.start()
    assert queried == [1]
    assert owner.active_symbols() == []
    first = next(iter(c.runtime_operations.values()))
    assert first['command']['symbol'] == 'BTCUSDT'
    assert first['receipt']['status'] == 'RECONCILING'
    first['receipt']['status'] = 'BLOCKED'
    c.progress()
    assert queried == [1, 1]
    assert {op['command']['symbol'] for op in c.runtime_operations.values()} == {'BTCUSDT', 'ETHUSDT'}
    assert owner.active_symbols() == []
    assert c.checkpoint.writes == []


def test_static_members_are_validated_and_subscription_leases_not_duplicated():
    from types import SimpleNamespace
    owner = native.RuntimeUniverse(['BTCUSDT'])
    owner.add_cold('ETHUSDT')
    owner.set_warming('ETHUSDT')
    c = caller_controller(owner)
    calls = []
    c.strategy.subscribe_quotes = lambda iid:calls.append(('quote', iid))
    c.strategy.subscribe_trades = lambda iid:calls.append(('trade', iid))
    c.strategy.subscribe_book_deltas = lambda iid, *args, **kw:calls.append(('book', iid))
    c.strategy.native_quote_owner = SimpleNamespace(instrument_ids=c.strategy.instrument_ids,
        sync_membership=lambda ids: calls.append(('sync', ids)))
    c._sync_members(subscribe=True)
    c._sync_members(subscribe=True)
    assert calls == []
    assert len(c.subscription_calls) == 6
    assert {row[0] for row in c.subscription_calls} == {'mark_prices', 'index_prices', 'funding_rates'}
    assert {str(i) for i in c.strategy.instrument_ids} == {'BTCUSDT-PERP.BINANCE', 'ETHUSDT-PERP.BINANCE'}


@pytest.mark.parametrize('count', [20, 32, 64])
def test_hot_add_has_no_fixed_twenty_member_limit(count):
    owner = native.RuntimeUniverse(['C' + str(i) for i in range(count)])
    c = caller_controller(owner)
    c._restore_status = 'PRESENT'
    prepared = []
    c._prepare = lambda operation: prepared.append(operation['command']['symbol'])
    c._persist = lambda: None
    c.runtime_universe_command(dict(schema_version='HOT_UNIVERSE_V1', action='add', operation_id='add-extra',
        symbol='EXTRA', base_qty='1', expected_universe_version=owner.universe_version()))
    assert owner.member_state('EXTRA') == 'Warming'
    assert not owner.admitted('EXTRA')
    assert len(owner.snapshot()['members']) == count + 1
    assert prepared == ['EXTRA']


@pytest.mark.parametrize('remote_fault', [None, 'missing', 'account', 'coverage'])
def test_native_retirement_remote_evidence_and_owned_counts_bind_removal(remote_fault):
    from types import SimpleNamespace
    import copy
    owner = native.RuntimeUniverse(['BTCUSDT'])
    c = caller_controller(owner)
    c._started, c._restore_status = True, 'PRESENT'
    scope = dict(scope_mode='Explicit', ids=['BTCUSDT-PERP.BINANCE'], version=1, session='session-1')
    owner.begin_drain('BTCUSDT')
    calls = []
    c.native_handle = SimpleNamespace(reconciliation_scope_snapshot=lambda: copy.deepcopy(scope),
        reconciliation_receipts=lambda: {'BINANCE': {'account_id': 'BINANCE-001'}},
        request_reconciliation_scope_retirement=lambda *args: calls.append(args))
    assert command(c, 'remove', 'remove-1')['status'] == 'RETIRING'
    assert calls == [([], 1, 'remove-1:retire')]
    assert owner.member_state('BTCUSDT') == 'Draining'
    retirement = dict(operation_id='remove-1:retire', session='session-1', scope_version=1,
        status='Applied', remaining_barriers=[], ids=[], targets=['BTCUSDT-PERP.BINANCE'],
        remote_receipts={'BINANCE': dict(client_id='BINANCE', account_id='BINANCE-001',
            clean=True, reports_complete=True, coverage_complete=True,
            native_query_source='native', queried_instruments=['BTCUSDT-PERP.BINANCE'])})
    if remote_fault == 'missing':
        del retirement['remote_receipts']
    elif remote_fault == 'account':
        retirement['remote_receipts']['BINANCE']['account_id'] = 'OTHER'
    elif remote_fault == 'coverage':
        retirement['remote_receipts']['BINANCE']['coverage_complete'] = False
    c.native_handle.reconciliation_scope_retirement_receipt = lambda _: retirement
    scope.update(version=2, ids=[])
    c.progress()
    if remote_fault:
        assert owner.member_state('BTCUSDT') == 'Draining'
        assert c.runtime_operations['remove-1']['receipt']['status'] == 'BLOCKED'
        assert c.checkpoint.writes == []
    else:
        assert owner.member_state('BTCUSDT') == 'Removed'
        assert c.runtime_operations['remove-1']['receipt']['status'] == 'CHECKPOINT_PENDING'
        c.progress()
        assert c.runtime_operations['remove-1']['receipt']['status'] == 'COMPLETED'
    assert not c.ready('BTCUSDT')


def test_restored_outside_config_quantity_survives_next_checkpoint():
    import json
    from nautilus_trader.model import InstrumentId
    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    manifest = dict(schema='HOT_UNIVERSE_V1', strategy_id='S', universe_version=2,
        members={'BTCUSDT':dict(state='Paused', member_epoch=1, member_version=1),
                 'ETHUSDT':dict(state='Paused', member_epoch=1, member_version=2, base_qty='0.25')})
    c = caller_controller(owner, manifest)
    c.strategy.instrument_ids = tuple(InstrumentId.from_str(symbol + '-PERP.BINANCE')
                                      for symbol in manifest['members'])
    c.start()
    c._auto_resume_pending = []
    command(c, 'pause', 'pause-after-restore')
    payload = json.loads(c.checkpoint.writes[-1][1])
    assert payload['members']['ETHUSDT']['base_qty'] == '0.25'
    assert c.origins == {'ETHUSDT': {'base_qty': '0.25'}}
    restored, _ = controller_module.restore_runtime_universe_manifest(native, payload, ['BTCUSDT'])
    assert restored.member_epoch('ETHUSDT') == owner.member_epoch('ETHUSDT')


@pytest.mark.parametrize('action', ['pause', 'drain'])
def test_pause_drain_cancel_only_same_account_owned_orders_without_flatten(action):
    from types import SimpleNamespace
    owner = native.RuntimeUniverse(['BTCUSDT'])
    c = caller_controller(owner)
    c._restore_status = 'PRESENT'
    c.strategy.account_id = 'BINANCE-001'
    own = SimpleNamespace(strategy_id='S', account_id='BINANCE-001', client_order_id='owned')
    foreign = SimpleNamespace(strategy_id='OTHER', account_id='BINANCE-001', client_order_id='foreign')
    rows = [own, foreign]
    c.cache.orders_open = lambda **_:rows
    c.cache.orders_inflight = lambda **_:[own]
    calls = []
    c.strategy.cancel_order = calls.append
    command(c, action, action + '-cancel')
    assert calls == ['owned']
    assert rows == [own, foreign]
    assert not owner.admitted('BTCUSDT')


@pytest.mark.parametrize('corruption', ['foreign', 'unknown', 'account', 'quantity', 'orders'])
def test_nonflat_native_report_rejects_foreign_unknown_or_unreconciled(corruption):
    from types import SimpleNamespace
    c = caller_controller(native.RuntimeUniverse(['BTCUSDT']))
    position = SimpleNamespace(strategy_id='S', account_id='BINANCE-001', signed_qty=2)
    row = dict(covered=True, query_error=None, order_reports=[],
               position_reports=[dict(signed_decimal_qty='2')])
    iid = 'BTCUSDT-PERP.BINANCE'
    receipt = dict(account_id='BINANCE-001', expected_instruments=[iid], per_instrument={iid:row})
    if corruption == 'foreign':
        position.strategy_id = 'OTHER'
    elif corruption == 'unknown':
        position.strategy_id = None
    elif corruption == 'account':
        position.account_id = 'OTHER-001'
    elif corruption == 'quantity':
        position.signed_qty = 1
    else:
        row['order_reports'] = [{'client_order_id':'residual'}]
    c.cache.positions_open = lambda **_:[position]
    assert not c._owned_position_report(receipt, iid)
