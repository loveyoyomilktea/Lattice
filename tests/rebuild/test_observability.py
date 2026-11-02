"""Read-only monitor and real existing capped sink acceptance."""
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_missing_monitor_sources_are_pending_not_invented_zero(tmp_path):
    from strategies.observability import Observability
    monitor = Observability(instrument_ids=('BTC.X',), cache=NS(), service=NS(), controller=NS())
    row = monitor.status()
    assert row['instruments'][0]['orders'] == {'status': 'PENDING', 'reason': 'CACHE_API_UNAVAILABLE'}
    assert row['instruments'][0]['estimate'] == 'PENDING'
    assert row['controller'] == {'status': 'PENDING', 'reason': 'CONTROLLER_API_UNAVAILABLE'}
    assert row['native_sim'] == {'status': 'PENDING', 'reason': 'NATIVE_SIM_UNAVAILABLE', 'loaded': False}
    assert row['counters']['sim_fills'] == 'PENDING'
    assert json.loads(monitor.status_json()) == row


def test_tool_uses_extracted_validator():
    import ast
    path = Path(__file__).resolve().parents[2] / 'tools/runtime_universe_command.py'
    imports = [node.module for node in ast.walk(ast.parse(path.read_text()))
               if isinstance(node, ast.ImportFrom) and
               any(alias.name == 'validate_runtime_universe_command' for alias in node.names)]
    assert imports == ['strategies.universe_controller']


def test_native_callback_counts_do_not_assume_sim_fills():
    from strategies.observability import Observability
    class Attribution:
        def snapshot(self, include_history):
            assert include_history is False
            return {'fill_updates': 7, 'SIM': {'native_owner': True}}
    class Controller:
        def runtime_universe_command(self, command):
            assert command == {'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status'}
            return {'snapshot': {'members': [('BTC.X', 'Paused', 1, 1)]}}
    class Cache:
        def orders_open(self, **kwargs):
            assert kwargs == {'instrument_id': 'BTC.X', 'strategy_id': 'S'}
            return [NS(client_order_id='O1', status='ACCEPTED', side='BUY', price='12', quantity='2', leaves_qty='1')]
        def positions_open(self, **kwargs):
            return []
    monitor = Observability(instrument_ids=('BTC.X',), cache=Cache(), strategy_id='S',
        service=NS(attribution=Attribution(), _observations={'BTC.X': {'sigma': .2, 'kappa': 3}}), controller=Controller())
    event = NS(instrument_id='BTC.X', ts_event=123)
    monitor.observe_accepted(event)
    monitor.observe_fill(event)
    row = monitor.status()
    assert row['counters'] == {'accepted_callbacks': 1, 'fill_callbacks': 1, 'sim_fills': 7}
    assert row['instruments'][0]['orders'][0]['client_order_id'] == 'O1'
    assert row['instruments'][0]['positions'] == []
    assert row['instruments'][0]['estimate'] == {'sigma': .2, 'kappa': 3}
    assert row['instruments'][0]['callbacks'] == {'accepted': 123, 'fill': 123}
    assert row['controller']['snapshot']['members'][0][1] == 'Paused'
    monitor.service.attribution = None
    assert monitor.status()['counters']['sim_fills'] == 'PENDING'
    with pytest.raises(ValueError, match='foreign'):
        monitor.observe_fill(NS(instrument_id='ETH.X', ts_event=123))
    monitor.max_status_bytes = 256
    assert len(monitor.status_json().encode()) <= 256
    assert monitor.status()['reason'] == 'STATUS_BYTE_LIMIT'


def test_production_sink_defaults_without_large_write(tmp_path):
    from strategies.observability import create_event_sink
    sink = create_event_sink(tmp_path / 'events')
    status = sink.snapshot()
    assert status['segment_policy'] == 'ROLLING_RECENT'
    assert status['max_file_bytes'] == 512 * 1024 * 1024
    assert status['max_files'] == 3
    assert not list(tmp_path.iterdir())
    assert sink.stop(timeout=1)
    with pytest.raises(ValueError):
        create_event_sink(tmp_path / 'bad', max_files=4)


def test_real_rotation_preserves_referenced_segment_and_current_writer(tmp_path):
    from strategies.observability import create_event_sink, pin_command_inputs
    sink = create_event_sink(tmp_path / 'events', max_file_bytes=512, capacity=64)
    sink.start()
    identity = {'generation': 1}
    try:
        pin_command_inputs(sink, identity, order_id='O1', symbol='BTC',
                           snapshot={'price': '10'}, admission={'ok': True})
        wait_written(sink, 1)
        token = identity['evidence_reference_token']
        protected = Path(sink.reference_status(token)['segment_path'])
        evidence = protected.read_bytes()
        for n in range(20):
            assert sink.enqueue('lifecycle', {'event': 'callback', 'n': n, 'padding': 'x' * 200})
            wait_written(sink, n + 2)
        status = sink.snapshot()
        assert status['disk_files'] == 3
        assert status['disk_evicted_segments'] > 0
        assert protected.read_bytes() == evidence
        assert status['disk_bytes'] <= 3 * 512
        manifest = json.loads((tmp_path / 'events.manifest.json').read_text())
        assert manifest
        assert sink.enqueue('lifecycle', {'event': 'still_writable'})
        wait_written(sink, 22)
        assert not sink.fail_closed
        assert sum(p.stat().st_size for p in tmp_path.iterdir()) < 10000
    finally:
        assert sink.stop(timeout=3)


def test_loaded_nt_cache_monitor_is_readonly_and_detached():
    from nautilus_trader.common import Cache
    from nautilus_trader.model import InstrumentId
    from strategies.observability import Observability
    cache = Cache()
    before = cache.owned_state_snapshot_json()
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    monitor = Observability(instrument_ids=(iid,), cache=cache, service=NS(), controller=NS())
    status = monitor.status()
    assert status['instruments'][0]['orders'] == []
    assert status['instruments'][0]['positions'] == []
    assert status['instruments'][0]['estimate'] == 'PENDING'
    assert cache.owned_state_snapshot_json() == before
    status['instruments'].clear()
    assert len(monitor.status()['instruments']) == 1


def test_loaded_native_sim_absence_is_explicit_not_zero():
    import lattice_py as native
    from strategies.observability import Observability
    attribution_type = getattr(native, 'NettingAttribution', None)
    attribution = attribution_type() if attribution_type is not None else None
    monitor = Observability(instrument_ids=(), cache=NS(),
                            service=NS(attribution=attribution), controller=NS())
    result = monitor.status()
    if attribution_type is None:
        assert result['native_sim']['loaded'] is False
        assert result['native_sim']['reason'] == 'NATIVE_SIM_UNAVAILABLE'
        assert result['counters']['sim_fills'] == 'PENDING'
    else:
        assert result['native_sim']['loaded'] is True
        assert result['counters']['sim_fills'] == attribution.snapshot(False)['fill_updates']


def test_native_identifiers_survive_status_projection():
    from nautilus_trader.model import ClientOrderId, OrderSide, OrderStatus, Price, Quantity
    from strategies.observability import Observability
    class Cache:
        def orders_open(self, **kwargs):
            return [NS(client_order_id=ClientOrderId('NATIVE-1'), status=OrderStatus.ACCEPTED,
                       side=OrderSide.BUY, price=Price.from_str('12.00'),
                       quantity=Quantity.from_str('2.0'), leaves_qty=Quantity.from_str('1.0'))]
    monitor = Observability(instrument_ids=('BTC.X',), cache=Cache(), service=NS(), controller=NS())
    order = monitor.status()['instruments'][0]['orders'][0]
    assert order['client_order_id'] == 'NATIVE-1'
    assert order['status'] == 'ACCEPTED'
    assert order['price'] == '12.00'


def test_nested_native_sim_fill_updates_are_not_zero():
    from strategies.observability import Observability
    monitor = Observability(instrument_ids=(), cache=NS(), controller=NS(),
        service=NS(attribution=NS(snapshot=lambda _: {'native_sim': {'fill_updates': 9}})))
    assert monitor.status()['counters']['sim_fills'] == 9


def test_observer_enqueues_actual_callbacks_readiness_and_status(tmp_path):
    from strategies.observability import Observability, create_event_sink
    sink = create_event_sink(tmp_path / 'events', max_file_bytes=512, max_event_bytes=512)
    sink.start()
    observer = Observability(instrument_ids=('BTC.X',), cache=NS(), service=NS(),
                             controller=NS(), sink=sink)
    try:
        observer.observe_accepted(NS(instrument_id='BTC.X', ts_event=1, client_order_id='O1'))
        observer.observe_fill(NS(instrument_id='BTC.X', ts_event=2, client_order_id='O1'))
        observer.observe_readiness('BTC.X', 'READY')
        observer.status()
        wait_written(sink, 4 if hasattr(sink, 'enqueue_diagnostic') else 3)
    finally:
        assert sink.stop(timeout=3)
    manifest = json.loads((tmp_path / 'events.manifest.json').read_text())
    rows = [json.loads(line)['payload'] for segment in manifest['segments']
            for line in (tmp_path / segment['name']).read_text().splitlines()]
    assert not sink.fail_closed
    expected = ['accepted', 'fill', 'readiness']
    if hasattr(sink, 'enqueue_diagnostic'):
        expected.append('status')
    assert [r['event'] for r in rows] == expected
    assert rows[0]['order_id'] == 'O1'


def test_dispatch_token_is_sink_owned_and_native_ack_is_required(tmp_path):
    from strategies.observability import Observability, create_event_sink
    sink = create_event_sink(tmp_path / 'events', max_file_bytes=512, capacity=64)
    sink.start()
    observer = Observability(instrument_ids=('BTC.X',), cache=NS(), service=NS(),
                             controller=NS(), sink=sink)
    order = NS(client_order_id='O1', instrument_id='BTC.X', tags=[])
    snapshot = {'price': '10'}
    try:
        token = observer.pin_dispatch(order, snapshot=snapshot, admission={'ok': True})
        assert isinstance(token, str)
        snapshot['price'] = '99'
        wait_written(sink, 1)
        assert sink.reference_status(token)['reference_identity'] == ('O1',)
        protected = Path(sink.reference_status(token)['segment_path'])
        assert json.loads(protected.read_text())['payload']['snapshot']['price'] == '10'
        for n in range(12):
            assert sink.enqueue('lifecycle', {'padding': 'x' * 200, 'n': n})
            wait_written(sink, n + 2)
        assert protected.exists()
        assert observer.poll_retirement(7) is False  # no native receipt API
        assert sink.reference_status(token)['state'] == 'written'
        # Native poll is the trust boundary, not a passed-in proof-shaped dict.
        observer.cache = NS(poll_terminal_retirement=lambda request: None)
        assert observer.poll_retirement(7) is False
        observer.cache = NS(poll_terminal_retirement=lambda request: {'status': 'STALE', 'request_id': request})
        assert observer.poll_retirement(7) is False
        observer.cache = NS(poll_terminal_retirement=lambda request: {
            'request_id': request, 'owner_id': 'native', 'lease_id': 'lease',
            'reset_generation': 1, 'orders': [('O1', 3, 'event-id')], 'positions': [], 'accounts': []})
        assert observer.poll_retirement(7) is True
        with pytest.raises(KeyError):
            sink.reference_status(token)
    finally:
        assert sink.stop(timeout=3)


def test_all_segments_pinned_pause_new_dispatch_without_deleting(tmp_path):
    from strategies.observability import Observability, create_event_sink
    sink = create_event_sink(tmp_path / 'events', max_file_bytes=512, capacity=64)
    sink.start()
    observer = Observability(instrument_ids=('BTC.X',), cache=NS(), service=NS(),
                             controller=NS(), sink=sink)
    paths = []
    try:
        for n in range(3):
            token = observer.pin_dispatch(NS(client_order_id=f'O{n}', instrument_id='BTC.X'),
                snapshot={'padding': 'x' * 160}, admission={'ok': True})
            wait_written(sink, n + 1)
            paths.append(Path(sink.reference_status(token)['segment_path']))
        assert len(set(paths)) == 3
        assert sink.enqueue('lifecycle', {'padding': 'x' * 300})
        deadline = time.monotonic() + 3
        while not sink.fail_closed and time.monotonic() < deadline:
            time.sleep(.005)
        assert sink.fail_closed
        with pytest.raises(RuntimeError, match='dispatch denied'):
            observer.pin_dispatch(NS(client_order_id='O4', instrument_id='BTC.X'),
                                  snapshot={}, admission={})
        assert all(path.exists() for path in paths)
        assert sink.snapshot()['disk_files'] == 3
        # Real loaded native Cache cannot produce an ACK without a backend/request.
        from nautilus_trader.common import Cache
        observer.cache = Cache()
        with pytest.raises(ValueError):
            observer.poll_retirement(987654)
        assert all(len(sink.reference_tokens(f'O{n}')) == 1 for n in range(3))
    finally:
        sink.stop(timeout=3)  # unwritten suffix is intentionally retained


def wait_written(sink, n):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if sink.snapshot()['written'] >= n:
            return
        time.sleep(.005)
    pytest.fail(str(sink.snapshot()))


@pytest.mark.parametrize('exc_type', [RuntimeError, ValueError, TypeError, AttributeError])
def test_reader_errors_are_classified_without_secrets(exc_type, caplog):
    from strategies.observability import Observability
    def broken(*args, **kwargs):
        raise exc_type('SECRET-token-123')
    monitor = Observability(instrument_ids=('BTC.X',),
        cache=NS(orders_open=broken), service=NS(attribution=NS(snapshot=broken)),
        controller=NS(runtime_universe_command=broken))
    result = monitor.status()
    for result_part, code in [(result['instruments'][0]['orders'], 'CACHE_READ_FAILED'),
                              (result['controller'], 'CONTROLLER_READ_FAILED'),
                              (result['native_sim'], 'NATIVE_SIM_SNAPSHOT_UNAVAILABLE')]:
        assert result_part['status'] == 'PENDING'
        assert result_part['reason'] == code
        assert result_part['error'] == {'classification': code, 'type': exc_type.__name__}
        assert code in caplog.text
    assert 'SECRET-token-123' not in json.dumps(result) + caplog.text


def test_dynamic_service_membership_is_read_fresh_without_authority():
    from strategies.observability import Observability
    from nautilus_trader.model import InstrumentId
    btc = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    eth = InstrumentId.from_str('ETHUSDT-PERP.BINANCE')
    service = NS(instrument_ids=(btc,))
    monitor = Observability(instrument_ids=(btc,), cache=NS(), service=service, controller=NS())
    service.instrument_ids = (eth,)
    assert [r['instrument_id'] for r in monitor.status()['instruments']] == [str(eth)]
    monitor.observe_fill(NS(instrument_id=eth, ts_event=42))
    assert monitor.status()['instruments'][0]['callbacks'] == {'fill': 42}
    with pytest.raises(ValueError, match='foreign'):
        monitor.observe_fill(NS(instrument_id=btc, ts_event=43))
    assert service.instrument_ids == (eth,)


def test_native_market_status_missing_readers_are_explicit_pending():
    from strategies.observability import Observability
    observer = Observability(instrument_ids=['iid'], cache=object(),
        service=object(), controller=None)
    row = observer.status()['instruments'][0]
    assert row['market_data']['quote_count'] == 'PENDING'
    assert row['market_data']['trade_count'] == 'PENDING'
    assert row['market_data']['trading_status'] == 'PENDING'
    assert row['readiness']['reason'] == 'MEMBER_READINESS_UNAVAILABLE'


def test_compact_status_excludes_large_estimator_and_sim_collections():
    """Payload stress fixture, not native market-data or execution evidence."""
    from strategies.observability import Observability
    calls = []
    payload = {'fill_updates': 3, 'nt_raw': ['x' * 1000] * 2000,
               'native_sim': {'fill_updates': 3, 'spread_capture': 0.5,
                              'history': ['x' * 1000] * 2000}}
    def snapshot(include_history):
        calls.append(include_history)
        return payload
    ids = tuple(f'S{i}.X' for i in range(20))
    service = NS(attribution=NS(snapshot=snapshot), _observations={iid: {
        'sigma': '0.1', 'kappa': '3', 'history': ['x' * 1000] * 2000} for iid in ids})
    monitor = Observability(instrument_ids=ids, cache=NS(), service=service, controller=NS())
    result = monitor.compact_status()
    assert calls == [False]
    assert len(result['instruments']) == 20
    assert result['counters']['sim_fills'] == 3
    assert result['native_sim']['metrics']['spread_capture'] == 0.5
    assert all(row['estimate'] == {'sigma': '0.1', 'kappa': '3'} for row in result['instruments'])
    assert len(json.dumps(result).encode()) < 65500
    assert 'history' not in json.dumps(result) and 'nt_raw' not in result['native_sim']
    monitor.observe_accepted(NS(instrument_id=ids[0], ts_event=1))
    monitor.observe_fill(NS(instrument_id=ids[0], ts_event=2))
    updated = monitor.compact_status()['instruments']
    assert updated[0]['accepted_callbacks'] == updated[0]['fill_callbacks'] == 1
    assert updated[1]['accepted_callbacks'] == updated[1]['fill_callbacks'] == 0


def test_status_is_noncritical_and_pump_is_clock_paced(tmp_path, monkeypatch):
    from strategies.control_socket import RuntimeIO
    from strategies.observability import Observability, create_event_sink
    sink = create_event_sink(tmp_path / 'paced', capacity=16)
    observer = Observability(instrument_ids=('BTC.X',), cache=NS(), service=NS(), controller=NS(), sink=sink)
    now = [0.0]
    monkeypatch.setattr(time, 'monotonic', lambda: now[0])
    sink.start()
    calls = []
    replies = []
    runtime = RuntimeIO.__new__(RuntimeIO)
    runtime.strategy = NS(clock=NS(timestamp_ns=lambda: now[0]), native_quote_owner=NS(), execution_enabled=True)
    runtime.controller = NS(runtime_universe_command=lambda _: calls.append(1) or {'snapshot': {}})
    runtime.sink = sink
    runtime.observer = observer
    runtime.control = NS(pump=lambda event: replies.append(event), publish=lambda status: None)
    runtime._poll_retirement = lambda: None
    runtime._next_status_at = 0.0
    for _ in range(1000):
        runtime.pump()
    assert len(calls) == 1
    assert len(replies) == 1000
    assert not sink.fail_closed
    observer.observe_accepted(NS(instrument_id='BTC.X', ts_event=1))
    observer.observe_fill(NS(instrument_id='BTC.X', ts_event=2))
    assert sink.snapshot()['critical_rejected'] == 0
    now[0] = 1.0
    runtime.pump()
    assert len(calls) == 2
    assert observer._accepted == observer._fills == 1
    sink.stop(timeout=1)


def test_status_reads_never_consume_critical_capacity(tmp_path):
    from strategies.observability import Observability, create_event_sink
    sink = create_event_sink(tmp_path / 'status', capacity=16)
    observer = Observability(instrument_ids=(), cache=NS(), service=NS(), controller=NS(), sink=sink)
    for _ in range(1000):
        observer.compact_status()
    assert not sink.fail_closed
    assert sink.snapshot()['critical_rejected'] == 0
    sink.stop(timeout=1)


def test_status_uses_existing_diagnostic_admission_only():
    from strategies.observability import Observability
    calls = []
    sink = NS(enqueue_diagnostic=lambda kind, payload: calls.append((kind, payload)), snapshot=lambda: {})
    monitor = Observability(instrument_ids=(), cache=NS(), service=NS(), controller=NS(), sink=sink)
    monitor.compact_status()
    monitor.status()
    assert len(calls) == 2
    assert all(kind == 'status' and payload['event'] == 'status' for kind, payload in calls)


def test_resource_scalars_are_bounded():
    from strategies.control_socket import RuntimeIO
    result = RuntimeIO._resources()
    assert result['rss_bytes'] > 0
    assert result['cpu_user_seconds'] >= 0
    assert result['MemTotal_bytes'] > 0
    assert result['disk_free_bytes'] >= 0
    assert len(json.dumps(result)) < 1024
