"""Fail-closed activation supervisor; no venue operations or config toggles.

S0 is a Q0 control framework, NOT native enforcement. The operational CLI
remains closed until S3 supplies authenticated native activation/readback.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
NODES = ('CLOSED_SNAPSHOT', 'OPEN_REQUESTED', 'OPEN_EFFECTIVE',
         'EVIDENCE_CAPTURED', 'REVOKE_REQUESTED', 'REVOKE_EFFECTIVE',
         'TERMINAL_OBSERVED', 'RESTORED_CLOSED')


def initial_receipt():
    return {'contract': 'PRODUCTION_ACTIVATION_V1', 'native_effective': 'UNKNOWN',
            'trading_gate_restored': False, 'external_timeout': False,
            'runner_exit': None, 'signal': None,
            'activation_nodes': {node: {'status': 'UNPROVEN'} for node in NODES}}


def validate_lease(lease, *, now):
    """Validate a credential-free request, never proof of native permission."""
    import math
    import copy
    if type(now) not in (int, float) or not math.isfinite(now):
        raise ValueError('LEASE_CLOCK_INVALID')
    fields = {'schema', 'run_id', 'environment', 'account_identity', 'scope',
              'level', 'allowed_actions', 'request_budget', 'expires_at', 'recovery_policy'}
    if not isinstance(lease, dict) or set(lease) != fields:
        raise ValueError('LEASE_FIELDS_INVALID')
    fixture = lease['schema'] == 'Q0_ACTIVATION_FIXTURE_V1'
    if lease['schema'] not in ('PRODUCTION_ACTIVATION_V1', 'Q0_ACTIVATION_FIXTURE_V1'):
        raise ValueError('LEASE_SCHEMA_INVALID')
    read_actions = {'public_read', 'signed_read', 'preflight', 'readback', 'data'}
    trading_actions = read_actions | {'maker_open', 'exact_close', 'cancel_owned',
                                      'stop_reduce', 'target_update'}
    permitted = {'Q0': {'observe'}, 'Q1': read_actions,
                 'Q2': trading_actions - {'target_update'},
                 'Q3': trading_actions, 'Q4': trading_actions}
    level = lease['level']
    if (not isinstance(level, str) or level not in permitted
            or (fixture and (level != 'Q0' or lease['environment'] != 'Q0_FIXTURE'))
            or (not fixture and (level == 'Q0' or lease['environment'] != 'PRODUCTION'))):
        raise ValueError('LEASE_LEVEL_ENVIRONMENT_INVALID')
    for name in ('run_id', 'environment', 'account_identity', 'recovery_policy'):
        if not isinstance(lease[name], str) or not lease[name].strip():
            raise ValueError('LEASE_IDENTITY_INVALID')
    for name in ('scope', 'allowed_actions'):
        values = lease[name]
        if (not isinstance(values, list) or not values
                or any(not isinstance(v, str) or not v.strip() for v in values)
                or len(set(values)) != len(values)):
            raise ValueError('LEASE_SCOPE_INVALID')
    expiry = lease['expires_at']
    if (type(expiry) not in (int, float) or not math.isfinite(expiry)
            or expiry <= now or expiry - now > 86400):
        raise ValueError('LEASE_EXPIRED_OR_UNBOUNDED')
    if type(lease['request_budget']) is not int or lease['request_budget'] < 0:
        raise ValueError('LEASE_BUDGET_INVALID')
    if (not set(lease['allowed_actions']) <= permitted[level]
            or (level == 'Q2' and len(lease['scope']) != 1)
            or lease['recovery_policy'] != 'stop_and_preserve_unknown'):
        raise ValueError('LEASE_POLICY_INVALID')
    if fixture and lease['request_budget'] != 0:
        raise ValueError('FIXTURE_NETWORK_BUDGET_FORBIDDEN')
    return copy.deepcopy(lease)


def lease_allows(lease, action, scope, *, now):
    """Local contract projection only; native must recheck before sending."""
    try:
        validate_lease(lease, now=now)
    except (ValueError, TypeError):
        return False
    return action in lease['allowed_actions'] and scope in lease['scope']


def process_receipt(receipt, process):
    result = dict(receipt)
    result['supervisor'] = process
    result['external_timeout'] = process['external_timeout']
    if result['external_timeout'] or process.get('signal'):
        result['runner_autonomous_shutdown'] = False
    return result


def supervise_fixture(command, config_path, output, **kwargs):
    """Restricted Q0 wrapper over the shared process supervision kernel."""
    import tempfile
    path = Path(config_path)
    if not path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError('FIXTURE_PATH_REQUIRED')
    config = json.loads(path.read_bytes())
    if set(config) != {'environment', 'trading_enabled'} or config != {
            'environment': 'Q0_FIXTURE', 'trading_enabled': False}:
        raise ValueError('FIXTURE_CONFIG_REQUIRED')
    return supervise_child(command, path, output, **kwargs)


def supervise_child(command, config_path, output, *, secrets=(), active_timeout=1,
                    cleanup_timeout=1, popen=None, writer=None):
    """Shared bounded process kernel, no activation authority or venue logic.

    S3 must gate the canonical runner with native confirmation before calling
    this kernel. A child exit never proves native effective/revoked/restored.
    Configuration is observed only, never toggled or restored by overwriting.
    """
    import math
    import signal
    import subprocess
    import threading
    import time
    result = initial_receipt()
    result.update(exit_code=1, failure_reason=None, child_reaped=False)
    stdout, stderr = b'', b''
    proc = None
    previous = {}
    output_owned = False
    config_path, output = Path(config_path), Path(output)

    def on_signal(signum, frame):
        # Never unwind Popen before its returned child is assigned to proc.
        result['signal'] = signal.Signals(signum).name

    def fail(reason):
        result['failure_reason'] = reason

    def redacted(data):
        for secret in sorted((s.encode() if isinstance(s, str) else s
                              for s in secrets if s), key=len, reverse=True):
            data = data.replace(secret, b'[REDACTED]')
        return data

    def persist(path, data):
        data = redacted(data)
        if writer:
            writer(path, data)
        else:
            path.write_bytes(data)

    def stop_child():
        nonlocal stdout, stderr
        assert proc is not None
        # Ignore further interrupts during the strictly bounded cleanup.
        for sig in previous:
            signal.signal(sig, signal.SIG_IGN)
        try:
            proc.send_signal(signal.SIGINT)
            stdout, stderr = proc.communicate(timeout=cleanup_timeout)
        except subprocess.TimeoutExpired:
            fail('CLEANUP_TIMEOUT')
            proc.kill()
            stdout, stderr = proc.communicate(timeout=cleanup_timeout)
        result['child_reaped'] = proc.returncode is not None

    # Reject unsupported callers before config reads, handler changes or spawn.
    # Only a fresh failure-evidence directory is allowed on this path.
    if threading.current_thread() is not threading.main_thread():
        fail('MAIN_THREAD_REQUIRED')
        try:
            output.mkdir(parents=True, exist_ok=False)
            persist(output / 'process.json', (json.dumps(result, indent=2) + '\n').encode())
        except OSError:
            fail('EVIDENCE_WRITE_FAILED')
        return result

    before = None
    try:
        if any(type(t) not in (int, float) or not math.isfinite(t) or t <= 0
               or t > 86400 for t in (active_timeout, cleanup_timeout)):
            raise ValueError('INVALID_TIMEOUT')
        before = config_path.read_bytes()
        output.mkdir(parents=True, exist_ok=False)
        output_owned = True
        for sig in (signal.SIGTERM, signal.SIGINT):
            previous[sig] = signal.getsignal(sig)
            signal.signal(sig, on_signal)
        if result['signal']:
            fail('SUPERVISOR_SIGNAL')
        else:
            try:
                proc = (popen or subprocess.Popen)(command, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE)
            except OSError:
                fail('POPEN_FAILED')
        if proc is not None:
            deadline = time.monotonic() + active_timeout
            while True:
                if result['signal']:
                    fail('SUPERVISOR_SIGNAL')
                    stop_child()
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    result.update(external_timeout=True, signal='SIGINT')
                    fail('ACTIVE_TIMEOUT')
                    stop_child()
                    break
                try:
                    # Poll to observe the marker without interrupting ownership.
                    stdout, stderr = proc.communicate(timeout=min(remaining, 0.05))
                    result['child_reaped'] = proc.returncode is not None
                    if result['signal']:
                        fail('SUPERVISOR_SIGNAL')
                    break
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode != 0 and result['failure_reason'] is None:
                fail('RUNNER_FAILED')
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        if result['failure_reason'] is None:
            fail('SUPERVISION_FAILED')
    finally:
        if proc is not None:
            if proc.returncode is None:
                try:
                    proc.kill()
                    stdout, stderr = proc.communicate(timeout=cleanup_timeout)
                    result['child_reaped'] = proc.returncode is not None
                except (OSError, subprocess.SubprocessError):
                    fail('CHILD_REAP_UNCONFIRMED')
            result['runner_exit'] = proc.returncode
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        try:
            unchanged = before is not None and config_path.read_bytes() == before
            result['config_unchanged'] = unchanged
            if before is not None and not unchanged:
                fail('CONFIG_CONCURRENT_CHANGE')
        except OSError:
            result['config_unchanged'] = False
            fail('CONFIG_READBACK_FAILED')
        if not result['failure_reason'] and result['child_reaped']:
            result['exit_code'] = 0
        try:
            if not output_owned:
                raise OSError('EVIDENCE_DIRECTORY_NOT_OWNED')
            persist(output / 'stdout.log', stdout)
            persist(output / 'stderr.log', stderr)
            persist(output / 'process.json', (json.dumps(result, indent=2) + '\n').encode())
        except OSError:
            result.update(exit_code=1, failure_reason='EVIDENCE_WRITE_FAILED')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--orders', action='store_true')
    args = parser.parse_args()
    process = initial_receipt()
    process['failure_reason'] = 'ACTIVATION_NATIVE_ENFORCEMENT_UNAVAILABLE'
    for node in NODES:
        process['activation_nodes'][node] = {
            'status': 'FAILED' if node == 'OPEN_EFFECTIVE' else (
                'NOT_ATTEMPTED' if node in {'OPEN_REQUESTED', 'EVIDENCE_CAPTURED',
                                          'REVOKE_REQUESTED'} else 'UNPROVEN'),
            'reason': process['failure_reason']}
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / 'process.json').write_text(json.dumps(process, indent=2) + '\n')
    except OSError:
        print(json.dumps({'failure_reason': 'EVIDENCE_WRITE_FAILED'}), file=sys.stderr)
        return 1
    print(json.dumps({'output': str(args.output), **process}))
    return 1


if __name__ == '__main__':
    sys.exit(main())
