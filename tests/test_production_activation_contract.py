"""Q0-only supervision contracts; these tests never enable Production."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('production_supervisor', ROOT / 'tools/verify_production_lifecycle.py')
supervisor = importlib.util.module_from_spec(spec)
assert spec is not None and spec.loader is not None
spec.loader.exec_module(supervisor)


def test_active_lease_expires_without_renewal():
    lease = {'schema': 'Q0_ACTIVATION_FIXTURE_V1', 'run_id': 'fixture',
             'environment': 'Q0_FIXTURE', 'account_identity': 'synthetic',
             'level': 'Q0',
             'scope': ['FIXTURE'], 'allowed_actions': ['observe'],
             'request_budget': 0, 'expires_at': 110.0,
             'recovery_policy': 'stop_and_preserve_unknown'}
    assert supervisor.validate_lease(lease, now=100) == lease
    assert supervisor.lease_allows(lease, 'observe', 'FIXTURE', now=109)
    assert not supervisor.lease_allows(lease, 'observe', 'FIXTURE', now=110)
    assert not supervisor.lease_allows(lease, 'submit', 'FIXTURE', now=100)
    assert not supervisor.lease_allows(lease, 'observe', 'OTHER', now=100)


def test_invalid_leases_fail_closed():
    import pytest
    for lease in ({}, {'schema': 'PRODUCTION_ACTIVATION_V1', 'credentials': 'secret'}):
        with pytest.raises(ValueError):
            supervisor.validate_lease(lease, now=100)


def test_cli_refuses_without_native_enforcement_without_reading_config(tmp_path, monkeypatch):
    monkeypatch.setattr(supervisor, 'ROOT', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['verify', '--orders', '--output', str(tmp_path / 'evidence')])
    assert supervisor.main() == 1
    receipt = json.loads((tmp_path / 'evidence/process.json').read_text())
    assert receipt['failure_reason'] == 'ACTIVATION_NATIVE_ENFORCEMENT_UNAVAILABLE'
    assert receipt['trading_gate_restored'] is False
    assert receipt['native_effective'] == 'UNKNOWN'
    assert len(receipt['activation_nodes']) == 8
    assert receipt['activation_nodes']['OPEN_EFFECTIVE']['status'] == 'FAILED'
    assert all(node['status'] in {'NOT_ATTEMPTED', 'UNPROVEN', 'FAILED'}
               for node in receipt['activation_nodes'].values())



def production_lease():
    return {'schema': 'PRODUCTION_ACTIVATION_V1', 'run_id': 'synthetic-request',
            'environment': 'PRODUCTION', 'account_identity': 'synthetic',
            'level': 'Q2', 'scope': ['FIXTURE'],
            'allowed_actions': ['maker_open', 'readback'],
            'request_budget': 2, 'expires_at': 110.0,
            'recovery_policy': 'stop_and_preserve_unknown'}


def test_lease_snapshot_is_detached():
    lease = production_lease()
    frozen = supervisor.validate_lease(lease, now=100)
    lease['scope'].append('OTHER')
    assert frozen['scope'] == ['FIXTURE']


def test_clock_and_level_bindings_fail_closed():
    import pytest
    for now in (float('nan'), float('inf'), True, '100'):
        with pytest.raises(ValueError):
            supervisor.validate_lease(production_lease(), now=now)
        assert not supervisor.lease_allows(production_lease(), 'maker_open', 'FIXTURE', now=now)
    mutations = [dict(level='Q1'), dict(scope=['A', 'B']),
                 dict(environment='Q0_FIXTURE'), dict(allowed_actions=['transfer']),
                 dict(expires_at=100), dict(expires_at=86501),
                 dict(request_budget=True), dict(level='Q5'),
                 dict(recovery_policy='ignore')]
    for mutation in mutations:
        lease = production_lease()
        lease.update(mutation)
        with pytest.raises(ValueError):
            supervisor.validate_lease(lease, now=100)


def test_fixture_wrapper_uses_common_kernel(tmp_path, monkeypatch):
    called = []
    def kernel(*args, **kwargs):
        called.append(args)
        return {'shared': True}
    monkeypatch.setattr(supervisor, 'supervise_child', kernel)
    config = tmp_path / 'fixture.json'
    config.write_text('{"environment":"Q0_FIXTURE","trading_enabled":false}')
    assert supervisor.supervise_fixture(['unused'], config, tmp_path / 'logs') == {'shared': True}
    assert len(called) == 1


class Child:
    returncode = None

    def __init__(self, mode, config=None):
        self.mode, self.config = mode, config
        self.calls = []

    def communicate(self, timeout):
        import subprocess
        self.calls.append(('communicate', timeout))
        # A live timed-out child stays live across supervisor polling slices;
        # only kill releases it, like the real SIGINT-ignoring subprocess test.
        if self.mode == 'timeout' and self.returncode is None:
            raise subprocess.TimeoutExpired('fixture', timeout)
        if self.mode == 'sigterm' and self.returncode is None:
            import os, signal
            self.mode = 'done'
            os.kill(os.getpid(), signal.SIGTERM)
        if self.config:
            self.config.write_text('{"trading_enabled": false, "concurrent": true}')
        self.returncode = self.returncode if self.returncode is not None else 0
        return b'secret-token stdout', b'secret-token stderr'

    def send_signal(self, sig):
        self.calls.append(('signal', sig))

    def kill(self):
        self.calls.append(('kill',))
        self.returncode = -9


def fixture_run(tmp_path, **kwargs):
    config = tmp_path / 'fixture.json'
    config.write_text('{"environment": "Q0_FIXTURE", "trading_enabled": false}')
    result = supervisor.supervise_fixture(
        [sys.executable, '-c', 'pass'], config, tmp_path / 'logs',
        secrets=['secret-token'], active_timeout=0.1, cleanup_timeout=0.1, **kwargs)
    return result, config


def test_popen_failure_is_a_failed_receipt(tmp_path):
    def fail(*args, **kwargs):
        raise OSError('secret-token cannot spawn')
    result, _ = fixture_run(tmp_path, popen=fail)
    assert result['exit_code'] == 1
    assert result['failure_reason'] == 'POPEN_FAILED'
    assert result['trading_gate_restored'] is False
    assert 'secret-token' not in (tmp_path / 'logs/process.json').read_text()


def test_second_timeout_kills_and_reaps(tmp_path):
    child = Child('timeout')
    result, _ = fixture_run(tmp_path, popen=lambda *a, **k: child)
    assert result['exit_code'] == 1
    assert result['failure_reason'] == 'CLEANUP_TIMEOUT'
    assert result['child_reaped'] is True
    assert ('kill',) in child.calls
    assert child.calls[-1][0] == 'communicate'
    assert result['runner_exit'] == -9


def test_sigterm_is_caught_and_never_promoted_to_success(tmp_path):
    import signal
    old = signal.getsignal(signal.SIGTERM)
    child = Child('sigterm')
    result, _ = fixture_run(tmp_path, popen=lambda *a, **k: child)
    assert result['failure_reason'] == 'SUPERVISOR_SIGNAL'
    assert result['signal'] == 'SIGTERM'
    assert result['exit_code'] == 1
    assert signal.getsignal(signal.SIGTERM) == old


def test_concurrent_config_change_is_not_overwritten(tmp_path):
    config = tmp_path / 'fixture.json'
    child = Child('done', config)
    result, path = fixture_run(tmp_path, popen=lambda *a, **k: child)
    assert json.loads(path.read_text())['concurrent'] is True
    assert result['failure_reason'] == 'CONFIG_CONCURRENT_CHANGE'
    assert result['trading_gate_restored'] is False


def test_logs_are_redacted_before_writer_receives_bytes(tmp_path):
    writes = []
    def writer(path, data):
        assert b'secret-token' not in data
        writes.append((path.name, data))
        path.write_bytes(data)
    result, _ = fixture_run(tmp_path, popen=lambda *a, **k: Child('done'), writer=writer)
    assert result['exit_code'] == 0
    assert {name for name, data in writes} == {'stdout.log', 'stderr.log', 'process.json'}
    assert result['native_effective'] == 'UNKNOWN'
    assert result['trading_gate_restored'] is False


def test_evidence_write_failure_cannot_return_success(tmp_path):
    def fail(*args):
        raise OSError('secret-token disk failed')
    child = Child('done')
    result, _ = fixture_run(tmp_path, popen=lambda *a, **k: child, writer=fail)
    assert result['exit_code'] == 1
    assert result['failure_reason'] == 'EVIDENCE_WRITE_FAILED'
    assert result['child_reaped'] is True


def test_existing_evidence_is_never_overwritten(tmp_path):
    output = tmp_path / 'logs'
    output.mkdir()
    original = b'preserve prior evidence'
    (output / 'stdout.log').write_bytes(original)
    called = []
    result, _ = fixture_run(tmp_path, popen=lambda *a, **k: called.append(True))
    assert result['exit_code'] == 1
    assert not called
    assert (output / 'stdout.log').read_bytes() == original


def test_spawn_signal_retains_real_child_ownership(tmp_path):
    import os
    import signal
    import subprocess
    import threading

    children = []
    returned = []
    original = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}

    def spawn_then_signal(*args, **kwargs):
        assert threading.current_thread() is threading.main_thread()
        child = subprocess.Popen(
            [sys.executable, '-c', 'import time; time.sleep(30)'], **kwargs)
        children.append(child)
        assert child.poll() is None
        os.kill(os.getpid(), signal.SIGTERM)
        returned.append(True)
        return child

    try:
        result, _ = fixture_run(tmp_path, popen=spawn_then_signal)
        observed = {'callback_returned': bool(returned),
                    'child_alive_after_supervision': children[0].poll() is None,
                    'receipt': result}
        print(json.dumps(observed, sort_keys=True))
        assert returned, 'signal unwound spawn before child ownership transfer'
        assert children[0].poll() is not None, 'supervisor leaked a live local child'
        assert result['child_reaped'] is True
        assert result['failure_reason'] == 'SUPERVISOR_SIGNAL'
        assert result['signal'] == 'SIGTERM'
        assert result['exit_code'] == 1
        assert result['external_timeout'] is False
        assert result['native_effective'] == 'UNKNOWN'
        assert all(node['status'] == 'UNPROVEN'
                   for node in result['activation_nodes'].values())
        assert json.loads((tmp_path / 'logs/process.json').read_text()) == result
        assert all(signal.getsignal(sig) == handler for sig, handler in original.items())
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=2)
            assert child.returncode is not None
        print('real local child safely reaped by test teardown')


def test_worker_thread_rejected_before_operational_side_effects(tmp_path, monkeypatch):
    import signal
    import threading

    config = tmp_path / 'fixture.json'
    config.write_text('{"environment":"Q0_FIXTURE","trading_enabled":false}')
    output = tmp_path / 'thread-rejection'
    calls, results, errors = [], [], []
    original_read = Path.read_bytes
    original_signal = signal.signal

    def read(path):
        if path == config:
            calls.append('config_read')
        return original_read(path)

    def install(*args):
        calls.append('signal_install')
        return original_signal(*args)

    def spawn(*args, **kwargs):
        calls.append('spawn')
        return Child('done')

    monkeypatch.setattr(Path, 'read_bytes', read)
    monkeypatch.setattr(signal, 'signal', install)

    def worker():
        try:
            results.append(supervisor.supervise_child(
                [sys.executable, '-c', 'pass'], config, output, popen=spawn))
        except BaseException as exc:
            errors.append(repr(exc))

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    print(json.dumps({'errors': errors, 'operational_calls': calls, 'results': results}))
    assert not errors, 'worker failure escaped finally instead of returning a receipt'
    assert not calls, 'unsupported thread performed operational side effects'
    assert len(results) == 1
    result = results[0]
    assert result['exit_code'] == 1
    assert result['failure_reason'] == 'MAIN_THREAD_REQUIRED'
    assert result['child_reaped'] is False
    assert result['runner_exit'] is None
    assert result['native_effective'] == 'UNKNOWN'
    assert all(node['status'] == 'UNPROVEN'
               for node in result['activation_nodes'].values())
    assert json.loads((output / 'process.json').read_text()) == result


def test_real_local_child_is_killed_and_reaped(tmp_path):
    config = tmp_path / 'fixture.json'
    config.write_text('{"environment": "Q0_FIXTURE", "trading_enabled": false}')
    result = supervisor.supervise_fixture(
        [sys.executable, '-c', 'import signal,time; signal.signal(signal.SIGINT, signal.SIG_IGN); time.sleep(30)'],
        config, tmp_path / 'logs', active_timeout=0.2, cleanup_timeout=0.1)
    assert result['failure_reason'] == 'CLEANUP_TIMEOUT'
    assert result['child_reaped'] is True
    assert result['runner_exit'] == -9

