import json
import os
import socket
import threading
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_redis_credentials_are_local_and_connection_fields_explicit(tmp_path, monkeypatch):
    import run
    env = tmp_path / 'project.env'
    env.write_text('LATTICE_REDIS_PASSWORD=test-only\nUNRELATED=not-exported\n')
    monkeypatch.delenv('LATTICE_REDIS_PASSWORD', raising=False)
    config = {'persistence': {'redis': dict(host='example.invalid', port=6380, ssl=True,
        connection_timeout=3, response_timeout=4, password_env='LATTICE_REDIS_PASSWORD')}}
    result = run.redis_parameters(config, env_path=env)
    assert result == dict(host='example.invalid', port=6380, ssl=True,
        connection_timeout=3, response_timeout=4, password='test-only', number_of_retries=0)
    assert 'LATTICE_REDIS_PASSWORD' not in os.environ
    assert run.parser().parse_args([]).redis_host is None


def test_socket_status_is_detached_and_commands_run_only_on_owner(tmp_path):
    from strategies.control_socket import ControlSocket
    calls = []
    server = ControlSocket(tmp_path / 'universe.sock', lambda c: calls.append(threading.get_ident()) or {'ok': True})
    snapshot = {'status': 'PENDING'}
    server.publish(snapshot)
    snapshot['status'] = 'MUTATED_AFTER_PUBLISH'
    server.start()
    try:
        assert server.path.stat().st_mode & 0o777 == 0o600
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            reply = str(tmp_path / 'reply.sock')
            client.bind(reply)
            client.settimeout(1)
            client.sendto(b'{"action":"status"}\n', str(server.path))
            assert json.loads(client.recv(65535))['status'] == 'PENDING'
            client.sendto(b'{"action":"pause","symbol":"BTCUSDT"}\n', str(server.path))
            import time
            deadline = time.monotonic() + 1
            while server.pending_count == 0 and time.monotonic() < deadline:
                time.sleep(.005)
            assert not calls
            server.pump()
            assert json.loads(client.recv(65535)) == {'ok': True}
            assert calls == [threading.get_ident()]
    finally:
        server.close()
    assert not server.path.exists()



def test_runtime_io_attaches_real_cache_and_closes_bounded_writer(tmp_path):
    from types import SimpleNamespace
    from nautilus_trader.common import Cache
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink
    sink = create_event_sink(tmp_path / 'events.jsonl', capacity=8,
                             max_file_bytes=512, max_files=3, max_event_bytes=512)
    from nautilus_trader.common import Clock
    strategy = SimpleNamespace(cache=Cache(), instrument_ids=(), native_quote_owner=None,
        clock=Clock.new_test(), strategy_id=None, execution_enabled=False)
    controller = SimpleNamespace(runtime_universe_command=lambda c: {
        'snapshot': {'universe_version': 0, 'members': []}})
    io = RuntimeIO(strategy, controller, sink, tmp_path / 'universe.sock')
    strategy.runtime_io = io
    assert strategy.observability is io.observer
    io.start()
    try:
        for index in range(4):
            assert sink.enqueue('quote', {'index': index, 'value': 'x' * 100}, symbol='BTCUSDT')
        io.pump()
        status = json.loads(io.control._snapshot)
        assert status['page_count'] == 1
        assert status['observability']['sink'] != 'PENDING'
    finally:
        io.close()
    assert io.strategy is None
    assert io.controller is None
    assert io.observer is None
    assert io.sink is None
    assert strategy.observability is None
    assert strategy.event_sink is None
    assert strategy.runtime_io is None
    assert sink.snapshot()['written'] == 5  # Four quotes plus persisted periodic status diagnostic.
    assert len(list(tmp_path.glob('*.jsonl*'))) <= 4


def test_socket_reply_failure_is_sanitized_and_bounded(tmp_path, caplog):
    from strategies.control_socket import ControlSocket
    server = ControlSocket(tmp_path / 'universe.sock', lambda c: {})
    server.start()
    try:
        server._reply(str(tmp_path / 'secret-token-missing.sock'), {'ok': True})
        assert server.last_transport_error == 'CONTROL_REPLY_FAILED:FileNotFoundError'
        assert 'CONTROL_REPLY_FAILED' in caplog.text
        assert 'FileNotFoundError' in caplog.text
        assert 'secret-token' not in caplog.text
        server._reply(str(tmp_path / 'missing.sock'), {'bad': float('nan')})
        assert server.last_transport_error == 'CONTROL_REPLY_FAILED:ValueError'
    finally:
        server.close()


def test_socket_close_releases_handler_on_owner_and_joins_reader(tmp_path):
    import weakref
    from strategies.control_socket import ControlSocket
    released = []
    class Owner:
        def command(self, command):
            return {}
        def __del__(self):
            released.append(threading.get_ident())
    owner = Owner()
    ref = weakref.ref(owner)
    server = ControlSocket(tmp_path / 'universe.sock', owner.command)
    server.start()
    reader = server._thread
    # Reader target must not retain the control/handler/native-owner graph.
    assert getattr(reader._target, '__self__', None) is not server
    del owner
    server.close()
    assert not reader.is_alive()
    assert server.handler is None
    assert ref() is None
    assert released == [threading.get_ident()]
    server.close()


def test_retirement_caller_fixture_single_request_and_cadence(tmp_path, monkeypatch):
    """Caller fixture only, not native durable ACK/fence validation."""
    from types import SimpleNamespace
    from nautilus_trader.common import Cache
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink
    import time
    now = [0.0]
    monkeypatch.setattr(time, 'monotonic', lambda: now[0])
    sink = create_event_sink(tmp_path / 'events.jsonl', capacity=8,
                             max_file_bytes=512, max_files=3, max_event_bytes=512)
    strategy = SimpleNamespace(cache=Cache(), instrument_ids=(), native_quote_owner=None,
        clock=SimpleNamespace(timestamp_ns=lambda: 1234567890123456789),
        strategy_id=None, execution_enabled=True)
    controller = SimpleNamespace(runtime_universe_command=lambda c: {'snapshot': {'members': []}})
    io = RuntimeIO(strategy, controller, sink, tmp_path / 'universe.sock')
    calls, polls = [], []
    class CallerCacheFixture:
        def request_due_terminal_retirement(self, ts_now, **kwargs):
            calls.append((threading.get_ident(), ts_now, kwargs))
            return len(calls)
    strategy.cache = CallerCacheFixture()
    states = iter(('PENDING', 'STALE', 'ACKED'))
    def poll(request_id):
        polls.append(request_id)
        sink._retirement_poll_state = next(states)
        return sink.retirement_poll_state == 'ACKED'
    io.observer.poll_retirement = poll
    io.observer.status = lambda: {}
    try:
        io.pump()
        assert io._retirement_request_id == 1
        now[0] = .09
        io.pump()
        assert len(calls) == 1 and not polls
        now[0] = .1
        io.pump()
        assert io._retirement_request_id == 1
        now[0] = .2
        io.pump()
        assert io._retirement_request_id is None
        now[0] = .31
        io.pump()
        now[0] = .42
        io.pump()
        assert io._retirement_request_id is None
        assert polls == [1, 1, 2]
        assert calls == [(threading.get_ident(), 1234567890123456789,
            dict(buffer_secs=3600, batch_limit=16, timeout_ms=5000,
                 account_lookback_secs=None))] * 2
    finally:
        io.close()


def test_real_native_unknown_receipt_latches_without_retry(tmp_path, monkeypatch, caplog):
    from types import SimpleNamespace
    from nautilus_trader.common import Cache, Clock
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink
    from strategies.netting_service import PendingMarketData
    import pytest
    import time
    sink = create_event_sink(tmp_path / 'events.jsonl', capacity=8,
                             max_file_bytes=512, max_files=3, max_event_bytes=512)
    def refresh():
        raise PendingMarketData('NATIVE_SIGMA_WARMUP')
    strategy = SimpleNamespace(cache=Cache(), clock=Clock.new_test(), instrument_ids=(),
        native_quote_owner=SimpleNamespace(refresh_protection=refresh),
        strategy_id=None, execution_enabled=True)
    controller = SimpleNamespace(runtime_universe_command=lambda c: {'snapshot': {'members': []}})
    io = RuntimeIO(strategy, controller, sink, tmp_path / 'universe.sock')
    io.observer.status = lambda: {}
    io._retirement_request_id = 987654
    try:
        io.pump()
        assert strategy.execution_enabled is False
        assert io._retirement_request_id == 987654
        assert 'NATIVE_RETIREMENT_FAILED' in caplog.text
        assert 'type=ValueError' in caplog.text
        assert 'unknown terminal receipt' not in caplog.text
        assert 'NATIVE_SIGMA_WARMUP' in caplog.text
        caplog.clear()
        strategy.execution_enabled = True  # Another callback cannot bypass latch.
        monkeypatch.setattr(time, 'monotonic', lambda: 1e20)
        io.pump()
        assert strategy.execution_enabled is False
        assert 'NATIVE_RETIREMENT_FAILED' not in caplog.text
        with pytest.raises(ValueError, match='unknown terminal receipt'):
            strategy.cache.poll_terminal_retirement(987654)
    finally:
        io.close()


def test_twenty_native_empty_members_status_is_compact_and_tool_readable(tmp_path):
    """Real empty native owners: no replayed quotes, fills, or fake samples."""
    import lattice_py as native
    from types import SimpleNamespace as NS
    from nautilus_trader.common import Cache, Clock
    from nautilus_trader.model import InstrumentId
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink
    from tools.runtime_universe_command import assemble_status_pages
    symbols = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT',
        'ADAUSDT', 'AVAXUSDT', 'LINKUSDT', 'DOTUSDT', 'LTCUSDT',
        'BCHUSDT', 'TRXUSDT', 'ATOMUSDT', 'UNIUSDT', 'ETCUSDT',
        'FILUSDT', 'NEARUSDT', 'APTUSDT', 'ARBUSDT', 'OPUSDT']
    ids = tuple(InstrumentId.from_str(f'{s}-PERP.BINANCE') for s in symbols)
    universe = native.RuntimeUniverse(symbols)
    calls = []
    def command(request):
        calls.append(request)
        return {'schema_version': 'HOT_UNIVERSE_V1', 'snapshot': {
            **universe.snapshot(), 'reference_ids': ['reference-' + 'x' * 100] * 1000},
            'restore_status': 'MISSING'}
    owner = NS(instrument_ids=ids, attribution=native.NettingAttribution())
    strategy = NS(cache=Cache(), clock=Clock.new_test(), instrument_ids=ids,
        native_quote_owner=owner, strategy_id=None, execution_enabled=False)
    sink = create_event_sink(tmp_path / 'events', max_event_bytes=512)
    io = RuntimeIO(strategy, NS(runtime_universe_command=command), sink, tmp_path / 'control.sock')
    before = strategy.cache.owned_state_snapshot_json()
    io.start()
    try:
        io.pump()
        raw = io.control._snapshot
        row = assemble_status_pages([json.loads(raw)])
        assert len(raw) < 65500
        assert row['member_count'] == 20
        assert len(row['observability']['instruments']) == 20
        assert len(calls) == 1  # One controller collection, not a duplicated owner snapshot.
        assert 'reference_ids' not in raw.decode()
        for member in row['observability']['instruments']:
            assert member['open_order_count'] == 0
            assert member['open_position_count'] == 0
            assert member['accepted_callbacks'] == member['fill_callbacks'] == 0
            assert member['estimate'] == 'PENDING'
            assert 'orders' not in member and 'positions' not in member
        assert strategy.cache.owned_state_snapshot_json() == before
        # Existing tool diagnostic contract, including multi-datagram reconstruction.
        from tools.runtime_universe_command import read_status
        import time
        replies = []
        errors = []
        def read():
            try:
                replies.append(read_status(io.control.path, diagnostic='BTCUSDT'))
            except Exception as error:
                errors.append(error)
        worker = threading.Thread(target=read)
        worker.start()
        deadline = time.monotonic() + 3
        while worker.is_alive() and time.monotonic() < deadline:
            io.control.pump()
            time.sleep(.001)
        worker.join(timeout=1)
        assert not worker.is_alive() and not errors
        assert len(replies[0]['controller']['snapshot']['reference_ids']) == 1000
        assert len(replies[0]['observability']['instruments']) == 1
    finally:
        io.close()
