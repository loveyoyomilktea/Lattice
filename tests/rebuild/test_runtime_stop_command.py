import json
import socket
import threading
import time
from types import SimpleNamespace


def test_stop_datagram_is_dispatched_on_owner_without_universe_controller(tmp_path):
    from nautilus_trader.common import Cache, Clock
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink

    calls = []
    strategy = SimpleNamespace(cache=Cache(), clock=Clock.new_test(), instrument_ids=(),
        native_quote_owner=None, strategy_id=None, execution_enabled=True,
        shutdown_system=lambda reason: calls.append((threading.get_ident(), reason)))
    def reject_controller(_command):
        raise AssertionError('stop must not reach universe controller')
    controller = SimpleNamespace(runtime_universe_command=reject_controller)
    sink = create_event_sink(tmp_path / 'events.jsonl')
    io = RuntimeIO(strategy, controller, sink, tmp_path / 'control.sock')
    io.start()
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            client.bind(str(tmp_path / 'client.sock'))
            client.settimeout(1)
            client.sendto(json.dumps({'schema_version': 'HOT_UNIVERSE_V1', 'action': 'stop',
                                      'operation_id': 'stop-1'}).encode(), str(io.control.path))
            deadline = time.monotonic() + 1
            while not io.control.pending_count and time.monotonic() < deadline:
                time.sleep(.005)
            assert not calls
            io.control.pump()
            assert json.loads(client.recv(65535)) == {'status': 'STOP_REQUESTED'}
            assert calls == [(threading.get_ident(), 'runtime control stop')]
    finally:
        io.close()