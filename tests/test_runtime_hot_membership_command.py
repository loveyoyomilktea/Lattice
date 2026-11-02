import json
import socket
import threading

from tools.runtime_universe_command import send_command


def test_hot_command_wire_carries_quantity_version_and_operation(tmp_path):
    server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    target = tmp_path / 'server.sock'
    server.bind(str(target))
    target.chmod(0o600)
    received = []
    def reply():
        data, address = server.recvfrom(4096)
        received.append(json.loads(data))
        server.sendto(json.dumps({'status': 'BLOCKED', 'pending': True}).encode(), address)
    thread = threading.Thread(target=reply)
    thread.start()
    try:
        response = send_command(target, 'add', 'SOLUSDT', base_qty='0.125',
                                operation_id='add-sol', expected_version=2, timeout=1)
        assert response == {'status': 'BLOCKED', 'pending': True}
        assert received == [{'schema_version': 'HOT_UNIVERSE_V1', 'action': 'add',
            'symbol': 'SOLUSDT', 'base_qty': '0.125', 'operation_id': 'add-sol',
            'expected_universe_version': 2}]
    finally:
        server.close()
        thread.join(2)


def test_hot_cli_accepts_explicit_version_operation_and_base_quantity(monkeypatch, capsys):
    from tools import runtime_universe_command as command
    captured = {}
    monkeypatch.setattr(command, 'send_command', lambda *args, **kwargs: captured.update(
        action=args[1], symbol=args[2], **kwargs) or {'status': 'BLOCKED', 'pending': True})
    monkeypatch.setattr('sys.argv', ['runtime_universe_command.py', '--socket', '/tmp/u.sock',
        'add', 'SOLUSDT', '--operation-id', 'op-1', '--expected-version', '4', '--base-qty', '0.125'])
    assert command.main() == 0
    assert captured == {'action': 'add', 'symbol': 'SOLUSDT', 'operation_id': 'op-1',
                        'expected_version': 4, 'base_qty': '0.125', 'timeout': 2.0}
    assert 'BLOCKED' in capsys.readouterr().out


def test_hot_cli_rejects_manual_leverage(monkeypatch):
    import pytest
    from tools import runtime_universe_command as command
    monkeypatch.setattr('sys.argv', ['runtime_universe_command.py', '--socket', '/tmp/u.sock',
        'add', 'SOLUSDT', '--leverage', '10'])
    with pytest.raises(SystemExit) as error:
        command.main()
    assert error.value.code == 2


def test_hot_sender_has_no_manual_leverage_parameter():
    import inspect
    assert 'leverage' not in inspect.signature(send_command).parameters


def test_hot_sender_rejects_set_leverage_before_socket_access(tmp_path):
    import pytest
    with pytest.raises(ValueError, match='explicit action'):
        send_command(tmp_path / 'absent.sock', 'set_leverage', 'SOLUSDT')
