"""CLI transport tests only; this provider does not model a trading lifecycle."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'tools/observe_hot_membership.py'


class Provider:
    def __init__(self, path, reply):
        self.path, self.reply, self.commands = path, reply, []
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.socket.bind(str(path))
        path.chmod(0o600)
        self.socket.settimeout(.05)
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.serve)

    def serve(self):
        while not self.done.is_set():
            try:
                data, address = self.socket.recvfrom(65535)
            except socket.timeout:
                continue
            command = json.loads(data)
            self.commands.append(command)
            response = self.reply(command)
            if isinstance(response, dict) and command['action'] == 'status' and 'universe_version' in response:
                response = dict(response, members=response.get('members', {}), snapshot_id='test-snapshot', page=0, page_count=1,
                                member_count=len(response.get('members', {})), complete=True)
            if response is not None:
                try:
                    self.socket.sendto(json.dumps(response).encode(), address)
                except FileNotFoundError:
                    pass

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.done.set()
        self.thread.join(2)
        self.socket.close()


def invoke(tmp_path, provider, phase='G2', operations=None, seconds='.15'):
    args = [sys.executable, str(TOOL), '--socket', str(provider.path),
            '--phase', phase, '--evidence-dir', str(tmp_path / 'evidence'),
            '--seconds', seconds, '--command-timeout-seconds', '.04',
            '--stop-timeout-seconds', '.04', '--stop-operation-id', 'test-stop']
    if operations is not None:
        path = tmp_path / 'operations.json'
        path.write_text(json.dumps(operations))
        args += ['--operation-json', str(path)]
    return subprocess.run(args, capture_output=True, text=True, timeout=15, cwd=ROOT)


def test_g2_records_exact_initial_status_and_stops_once(tmp_path):
    status = {'members': {'BTCUSDT': {'state': 'Active'}, 'ETHUSDT': {'state': 'Cold'}},
              'active_symbols': ['BTCUSDT'], 'universe_version': 7, 'remote_verified': None}
    with Provider(tmp_path / 'owner.sock', lambda cmd: status if cmd['action'] == 'status' else {'status': 'PENDING'}) as provider:
        result = invoke(tmp_path, provider)
    assert result.returncode == 0, result.stderr
    commands = provider.commands
    assert commands[0] == {'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status'}
    assert [c['action'] for c in commands].count('stop') == 1
    assert set(c['action'] for c in commands) == {'status', 'stop'}
    observed = json.loads((tmp_path / 'evidence/initial_status.json').read_text())
    assert all(observed[k] == v for k, v in status.items())
    assert observed['complete'] is True
    summary = json.loads((tmp_path / 'evidence/summary.json').read_text())
    assert summary['remote_terminal_clean'] is None
    assert summary['native_local_counts'] == 'UNAVAILABLE_FROM_STATUS'


def test_status_timeout_still_requests_stop_once(tmp_path):
    with Provider(tmp_path / 'owner.sock', lambda cmd: None) as provider:
        started = time.monotonic()
        result = invoke(tmp_path, provider)
        elapsed = time.monotonic() - started
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'stop']
    assert elapsed < 3
    summary = json.loads((tmp_path / 'evidence/summary.json').read_text())
    assert summary['stop_attempted'] is True
    assert summary['stop_error_type'] == 'TimeoutError'


def test_g2_rejects_operation_list_and_still_stops(tmp_path):
    with Provider(tmp_path / 'owner.sock', lambda cmd: {'universe_version': 7}) as provider:
        result = invoke(tmp_path, provider, operations=[])
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'stop']


def test_g1_stale_version_is_not_sent(tmp_path):
    operations = [{'action': 'drain', 'symbol': 'ETHUSDT', 'operation_id': 'drain-one',
                   'expected_universe_version': 6}]
    with Provider(tmp_path / 'owner.sock', lambda cmd: {'universe_version': 7}) as provider:
        result = invoke(tmp_path, provider, 'G1', operations, seconds='1.0')
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'status', 'stop']


def test_g1_add_uses_exact_payload_once_and_blocked_reply_stops(tmp_path):
    # Canonical hot-add inherits declarative global policy; static kappa and
    # per-symbol quote overrides are forbidden, including transport param files.
    operations = [{'action': 'add', 'symbol': 'ETHUSDT', 'operation_id': 'add-one',
                   'expected_universe_version': 7, 'base_qty': '0.010'}]
    def reply(cmd):
        if cmd['action'] == 'add':
            return {'status': 'BLOCKED', 'blocked_reasons': ['controlled transport rejection']}
        return {'universe_version': 7}
    with Provider(tmp_path / 'owner.sock', reply) as provider:
        result = invoke(tmp_path, provider, 'G1', operations)
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'status', 'add', 'stop']
    assert provider.commands[2] == {
        'schema_version': 'HOT_UNIVERSE_V1', 'action': 'add', 'symbol': 'ETHUSDT',
        'operation_id': 'add-one', 'expected_universe_version': 7,
        'base_qty': '0.010'}


@pytest.mark.parametrize('retired_field', ['param_file', 'quote_parameters'])
def test_g1_add_rejects_retired_quote_overrides_before_transport(tmp_path, retired_field):
    operation = {'action':'add', 'symbol':'ETHUSDT', 'operation_id':'retired-override',
        'expected_universe_version':7, 'base_qty':'0.010', retired_field:'unused.json'}
    with Provider(tmp_path / 'owner.sock', lambda cmd:{'universe_version':7}) as provider:
        result = invoke(tmp_path, provider, 'G1', [operation])
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'stop']


def test_g1_remove_is_blocked_when_local_counts_unavailable(tmp_path):
    operations = [{'action': 'remove', 'symbol': 'ETHUSDT', 'operation_id': 'remove-one',
                   'expected_universe_version': 7}]
    with Provider(tmp_path / 'owner.sock', lambda cmd: {'universe_version': 7}) as provider:
        result = invoke(tmp_path, provider, 'G1', operations)
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'status', 'stop']


def test_invalid_global_status_blocks_operations_and_stops(tmp_path):
    operations = [{'action': 'drain', 'symbol': 'ETHUSDT', 'operation_id': 'drain-one',
                   'expected_universe_version': 7}]
    with Provider(tmp_path / 'owner.sock', lambda cmd: {}) as provider:
        result = invoke(tmp_path, provider, 'G1', operations)
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'stop']


def test_duplicate_operation_ids_are_rejected_before_any_intent(tmp_path):
    operation = {'action': 'drain', 'symbol': 'ETHUSDT', 'operation_id': 'same',
                 'expected_universe_version': 7}
    with Provider(tmp_path / 'owner.sock', lambda cmd: {'universe_version': 7}) as provider:
        result = invoke(tmp_path, provider, 'G1', [operation, operation])
    assert result.returncode == 1
    assert [c['action'] for c in provider.commands] == ['status', 'stop']


class ObserverClock:
    """Advance observer time only; socket transport keeps its real clock."""

    def __init__(self, overshoot=0):
        self.now = 0.0
        self.overshoot = overshoot
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(round(seconds, 9))
        self.now = round(self.now + seconds + self.overshoot, 9)


def invoke_with_clock(tmp_path, provider, monkeypatch, clock):
    from types import SimpleNamespace
    from tools import observe_hot_membership

    # Replace only the observer's time dependency, not shared time/socket APIs.
    monkeypatch.setattr(observe_hot_membership, 'time', SimpleNamespace(
        monotonic=clock.monotonic, sleep=clock.sleep))
    return observe_hot_membership.main([
        '--socket', str(provider.path), '--phase', 'G2',
        '--evidence-dir', str(tmp_path / 'evidence'), '--seconds', '10.1',
        '--command-timeout-seconds', '1', '--stop-timeout-seconds', '1',
        '--stop-operation-id', 'test-stop'])


def test_ten_second_poll_preserves_raw_quote_fields(tmp_path, monkeypatch):
    status = {'universe_version': 7, 'quote_observations': {'ETHUSDT': {'updates': 12}}}
    clock = ObserverClock()
    with Provider(tmp_path / 'owner.sock', lambda cmd: status) as provider:
        result = invoke_with_clock(tmp_path, provider, monkeypatch, clock)
    assert result == 0
    assert [c['action'] for c in provider.commands] == ['status', 'status', 'stop']
    records = [json.loads(line) for line in (tmp_path / 'evidence/commands.jsonl').read_text().splitlines()]
    assert records[1]['elapsed_seconds'] == 10
    assert all(records[1]['reply'][k] == v for k, v in status.items())
    assert records[1]['reply']['complete'] is True
    assert clock.sleeps == [10, .1]
    assert clock.now == 10.1


def test_poll_does_not_run_at_or_after_deadline(tmp_path, monkeypatch):
    # Exact deadline and scheduler overshoot must both skip the next poll.
    for overshoot, wake_time in ((.1, 10.1), (.2, 10.2)):
        case = tmp_path / str(overshoot)
        case.mkdir()
        clock = ObserverClock(overshoot=overshoot)
        with Provider(case / 'owner.sock', lambda cmd: {'universe_version': 7}) as provider:
            result = invoke_with_clock(case, provider, monkeypatch, clock)
        assert result == 0
        assert [c['action'] for c in provider.commands] == ['status', 'stop']
        records = [json.loads(line) for line in (case / 'evidence/commands.jsonl').read_text().splitlines()]
        assert [record['action'] for record in records] == ['status', 'stop']
        assert records[-1]['elapsed_seconds'] == wake_time
        assert clock.sleeps == [10]  # No extension to recover a missed poll.
        assert clock.now == wake_time
