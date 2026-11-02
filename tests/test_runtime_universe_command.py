import importlib.util
import threading
import socket
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_control_sender_receives_runtime_acknowledgment(tmp_path):
    path = ROOT / 'tools/runtime_universe_command.py'
    assert path.exists(), 'operator command sender missing'
    spec = importlib.util.spec_from_file_location('universe_command', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    target = tmp_path / 'server.sock'
    server.bind(str(target))
    target.chmod(0o600)
    def acknowledge():
        data, address = server.recvfrom(4096)
        command = json.loads(data)
        server.sendto(json.dumps({**command, 'permit': 'Paused'}).encode(), address)
    thread = threading.Thread(target=acknowledge)
    thread.start()
    try:
        assert module.send_command(target, 'pause', 'BTCUSDT', timeout=1,
                                   operation_id='pause-1', expected_version=1)['permit'] == 'Paused'
    finally:
        thread.join(2)
        server.close()
