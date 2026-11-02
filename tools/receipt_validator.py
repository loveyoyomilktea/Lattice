from __future__ import annotations

import json
from datetime import datetime, timezone
import sys
from pathlib import Path

REQUIRED = {
    "project",
    "gate",
    "status",
    "code_revision",
    "runner_exit_code",
    "environment",
    "owner",
    "caller",
    "orders_submitted",
    "execution_client",
    "acceptance",
    "errors",
    "evidence_boundary",
    "testnet",
    "production_readiness",
}


def _integer(value, minimum=None):
    return type(value) is int and (minimum is None or value >= minimum)


NODES = (
    'CLOSED_SNAPSHOT', 'OPEN_REQUESTED', 'OPEN_EFFECTIVE', 'EVIDENCE_CAPTURED',
    'REVOKE_REQUESTED', 'REVOKE_EFFECTIVE', 'TERMINAL_OBSERVED', 'RESTORED_CLOSED',
)
READ_ACTIONS = {'public_read', 'signed_read', 'preflight', 'readback', 'data'}
ORDER_ACTIONS = {'maker_open', 'exact_close', 'cancel_owned', 'stop_reduce', 'target_update'}


def _utc(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None or stamp.utcoffset() != timezone.utc.utcoffset(stamp):
        raise ValueError('timestamp_not_utc')
    return stamp


def _activation(data):
    nodes = data['activation']
    if [n['node'] for n in nodes] != list(NODES):
        return ['activation_requires_eight_ordered_nodes']
    errors = []
    last_wall = None
    epochs = {}
    previous_epoch = None
    for n in nodes:
        wall = _utc(n['wall_time'])
        epoch, mono = n['monotonic_epoch'], n['monotonic_ns']
        if (not epoch or not _integer(mono, 0) or n['run_id'] != data['run_id']
                or n['q_level'] != data['q_level']):
            errors.append('activation_identity_or_clock')
        if last_wall is not None and wall < last_wall:
            errors.append('wall_time_rollback')
        if epoch in epochs and mono < epochs[epoch]:
            errors.append('monotonic_rollback_within_epoch')
        if epoch != previous_epoch and epoch in epochs:
            errors.append('monotonic_epoch_reused_after_restart')
        previous_epoch = epoch
        epochs[epoch] = mono
        last_wall = wall
    closed, requested, opened, _, _, revoked, terminal, restored = [n['snapshot'] for n in nodes]
    if closed['trading_enabled'] is not False or closed['active_lease'] is not None:
        errors.append('initial_state_not_closed')
    if requested['scope'] != data['scope'] or _utc(requested['expires_at']) <= _utc(nodes[2]['wall_time']):
        errors.append('invalid_lease_scope_or_expiry')
    if (opened['source'] != 'NATIVE' or not opened['readback_id']
            or opened['effective'] is not True or opened['scope'] != data['scope']
            or opened['orders_enabled'] is not (data['q_level'] in {'Q2', 'Q3', 'Q4'})):
        errors.append('activation_not_native_effective')
    if (revoked['source'] != 'NATIVE' or not revoked['readback_id']
            or revoked['new_risk_permitted'] is not False
            or revoked['queued_candidates_invalidated'] is not True):
        errors.append('revoke_not_native_effective')
    local, remote = terminal['local'], terminal['remote']
    if (local['source'] != 'NATIVE' or not local['snapshot_id']
            or remote['source'] != 'NATIVE' or not remote['readback_id']
            or 'orders_inflight' in remote or remote['unresolved_request_ids'] != []
            or any(type(local[k]) is not int or local[k] != 0
                   for k in ('orders_open', 'positions_open', 'orders_inflight'))
            or any(type(remote[k]) is not int or remote[k] != 0
                   for k in ('orders_open', 'positions_open'))):
        errors.append('terminal_not_confirmed_clean')
    if (any(restored[k] is not False for k in (
        'trading_enabled', 'network_requests_permitted', 'native_lease_valid'
    )) or restored['active_lease'] is not None
            or restored['process_stopped'] is not True or restored['connections_closed'] is not True
            or not closed['nontrading_config_hash']
            or restored['nontrading_config_hash'] != closed['nontrading_config_hash']):
        errors.append('restoration_not_confirmed')
    return errors


def _delivery(data, require_delivery=True):
    errors = []
    q = data['q_level']
    if require_delivery and (q == 'Q0' or data['environment'] != 'PRODUCTION'
            or data['status'] != 'DELIVERED_AT_' + q
            or any(data[k] != 'PASS' for k in (
                'source_status', 'loaded_status', 'production_status', 'recovery_status'
            )) or data.get('evidence_kind', 'VENUE') != 'VENUE'):
        errors.append('delivery_requires_all_layers_and_real_production')
    if data['runner_exit_code'] != 0 or data['actual_process_exit_code'] != 0:
        errors.append('delivery_with_nonzero_exit')
    artifact = data['artifact']
    if (not artifact['import_path'] or not artifact['input_revision']
            or artifact['functional_probe'] != 'PASS'
            or len(artifact['sha256']) != 64
            or any(c not in '0123456789abcdef' for c in artifact['sha256'])):
        errors.append('loaded_artifact_not_verified')
    scope = data['scope']
    symbols, actions = scope['symbols'], scope['allowed_actions']
    allowed = READ_ACTIONS if q == 'Q1' else READ_ACTIONS | ORDER_ACTIONS
    if q == 'Q2':
        allowed = allowed - {'target_update'}
    if (not actions or len(set(actions)) != len(actions) or set(actions) - allowed
            or len(set(symbols)) != len(symbols)
            or (q == 'Q2' and len(symbols) != 1)
            or (q in {'Q3', 'Q4'} and not symbols)):
        errors.append('invalid_allowed_scope')
    events, requests = data['events'], data['requests']
    for records, source in ((events, 'VENUE'), (requests, 'NATIVE')):
        ids = [r['id'] for r in records]
        if len(set(ids)) != len(ids) or any(not identity for identity in ids):
            errors.append('duplicate_or_empty_identity')
        for r in records:
            expected_source = 'NATIVE' if records is events and r.get('kind') == 'order_submitted' else source
            if (r['source'] != expected_source or r['action'] not in actions
                    or (r.get('symbol') is not None and r['symbol'] not in symbols)):
                errors.append('event_or_request_outside_scope')
    if not _integer(data['request_budget'], 0) or len(requests) > data['request_budget']:
        errors.append('request_budget_exceeded')
    if requests:
        nodes = data['activation']
        lease = nodes[1]['snapshot']
        opened = _utc(nodes[2]['wall_time'])
        expiry = _utc(lease['expires_at'])
        # No implicit extension: cleanup is bounded by both expiry and closure.
        closed = next((_utc(n['wall_time']) for n in nodes
                       if n['node'] == 'RESTORED_CLOSED'), expiry)
        deadline = min(expiry, closed, _utc(lease.get('cleanup_deadline', lease['expires_at'])))
        withdrawal = min([expiry] + [
            _utc(n['wall_time']) for n in nodes[2:]
            if n['node'] in {'REVOKE_REQUESTED', 'REVOKE_EFFECTIVE', 'RESTORED_CLOSED'}
            or any(n['snapshot'].get(k) is False for k in (
                'new_risk_permitted', 'trading_enabled', 'native_lease_valid',
                'network_requests_permitted'))
        ])
        if not 0 < (expiry - _utc(nodes[1]['wall_time'])).total_seconds() <= 86400:
            errors.append('lease_expired_or_unbounded')
        for request in requests:
            start, end = _utc(request['started_at']), _utc(request['ended_at'])
            if (not (opened <= start <= end <= deadline) or start >= closed
                    or (request['action'] in {'maker_open', 'target_update'}
                        and start >= withdrawal)):
                errors.append('request_outside_lease_or_invalid_span')
    if (len(requests) != data['venue_requests']
            or sum(e['kind'] == 'order_submitted' for e in events) != data['orders_submitted']):
        errors.append('event_request_count_mismatch')
    if q == 'Q1' and data['orders_submitted'] != 0:
        errors.append('q1_forbids_orders')
    if not require_delivery:
        return errors
    predicates = data['runtime_predicates']
    names = [p['name'] for p in predicates]
    if len(set(names)) != len(names) or not data['required_predicates']:
        errors.append('missing_or_duplicate_predicates')
    for name in data['required_predicates']:
        p = next((p for p in predicates if p['name'] == name), None)
        native_read = (q == 'Q1' and name in READ_ACTIONS
                       and p is not None and p.get('source') == 'NATIVE')
        available = ({r['id'] for r in requests
                      if r['source'] == 'NATIVE' and r['action'] == name}
                     if native_read else
                     {e['id'] for e in events if e['source'] == 'VENUE'
                      and e['kind'] == name and e['kind'] != 'order_submitted'})
        if (p is None or p['status'] != 'PASS' or p['q_level'] != q
                or (p['source'] != 'VENUE' and not native_read) or not p['event_ids']
                or not set(p['event_ids']) <= available):
            errors.append('required_runtime_event_unobserved:' + name)
    return errors + _activation(data)


def _construction(data):
    errors = []
    required = {
        'run_id', 'stage', 'q_level', 'environment', 'status', 'source_status',
        'loaded_status', 'production_status', 'recovery_status', 'source', 'tests',
        'runner_exit_code', 'actual_process_exit_code', 'orders_submitted',
        'venue_requests', 'scope', 'required_predicates', 'runtime_predicates', 'activation',
    }
    missing = sorted(required - data.keys())
    if missing:
        return ['missing=' + ','.join(missing)]
    if data['q_level'] not in {'Q0', 'Q1', 'Q2', 'Q3', 'Q4'}:
        errors.append('invalid_q_level')
    for field in ('runner_exit_code', 'actual_process_exit_code'):
        if not _integer(data[field]):
            errors.append('invalid_' + field)
    for field in ('orders_submitted', 'venue_requests'):
        if not _integer(data[field], 0):
            errors.append('invalid_' + field)
    if data['q_level'] == 'Q0' and (
        data['production_status'] == 'PASS' or data['orders_submitted'] != 0
        or data['venue_requests'] != 0 or data['environment'] != 'OFFLINE'
    ):
        errors.append('q0_is_not_production')
    if not data['run_id'] or not data['stage']:
        errors.append('missing_run_or_stage')
    axes = {'PASS', 'FAILED', 'PARTIAL', 'NOT_EXERCISED', 'NOT_REQUIRED', 'BLOCKED'}
    if any(data[k] not in axes for k in (
        'source_status', 'loaded_status', 'production_status', 'recovery_status'
    )):
        errors.append('invalid_layer_status')
    status = data['status']
    if status not in {'SOURCE_LOCAL_ACCEPTED', 'PARTIAL', 'FAILED', 'BLOCKED',
                       'WIRED_RUNTIME_UNEXERCISED', 'DELIVERED_AT_Q1',
                       'DELIVERED_AT_Q2', 'DELIVERED_AT_Q3', 'DELIVERED_AT_Q4'}:
        errors.append('invalid_status')
    accepted = status == 'SOURCE_LOCAL_ACCEPTED' or str(status).startswith('DELIVERED')
    if data['runner_exit_code'] != data['actual_process_exit_code']:
        errors.append('process_exit_mismatch')
    if accepted and (data['source_status'] != 'PASS' or data['actual_process_exit_code'] != 0):
        errors.append('source_acceptance_failed')
    if data['q_level'] == 'Q1' and data['orders_submitted'] != 0:
        errors.append('q1_forbids_orders')
    if data['loaded_status'] == 'PASS':
        artifact = data.get('artifact', {})
        if not all(artifact.get(k) for k in ('import_path', 'sha256', 'input_revision')) or artifact.get('functional_probe') != 'PASS':
            errors.append('missing_loaded_artifact')
    source = data['source']
    if not isinstance(source, dict) or any(not source.get(k) for k in (
        'parent_revision', 'contract_version', 'owner', 'caller'
    )):
        errors.append('invalid_source')
    tests = data['tests']
    if not isinstance(tests, list) or not tests:
        errors.append('missing_tests')
    else:
        for test in tests:
            if not isinstance(test, dict) or any(k not in test for k in (
                'phase', 'command', 'started_at', 'ended_at', 'exit_code', 'passed', 'failed', 'skipped'
            )):
                errors.append('invalid_test_record')
                continue
            if not _integer(test['exit_code']) or any(
                not _integer(test[k], 0) for k in ('passed', 'failed', 'skipped')
            ):
                errors.append('invalid_test_counts_or_exit')
            if test['phase'] not in {'RED', 'GREEN'} or not test['command']:
                errors.append('invalid_test_phase_or_command')
            if _utc(test['started_at']) > _utc(test['ended_at']):
                errors.append('test_time_rollback')
            if test['phase'] == 'GREEN' and (test['exit_code'] != 0 or test['failed'] != 0):
                errors.append('green_test_failed')
        if accepted and not any(t.get('phase') == 'GREEN' and _integer(t.get('passed'), 1)
                                and t.get('exit_code') == 0 and t.get('failed') == 0 for t in tests):
            errors.append('no_successful_green_tests')
    if (str(data['status']).startswith('DELIVERED') or data['production_status'] == 'PASS'):
        errors.extend(_delivery(data))
    elif data['q_level'] != 'Q0' and ('events' in data or 'requests' in data):
        errors.extend(_delivery(data, require_delivery=False))
    return errors


def validate(data) -> list[str]:
    """Return validation errors; empty means schema-consistent, not verified provenance.

    Construction receipts are opt-in. Legacy receipts retain their original rules.
    No future evidence/source commit is required to validate a local receipt.
    """
    if not isinstance(data, dict):
        return ['receipt_not_object']
    if data.get('schema') == 'CONSTRUCTION_RECEIPT_V1':
        try:
            return _construction(data)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError):
            return ['invalid_construction_field']
    missing = sorted(REQUIRED - data.keys())
    if missing:
        return ['missing=' + ','.join(missing)]
    if data['orders_submitted'] != 0 and data['environment'] not in {
        'TESTNET_ORDER_LIFECYCLE', 'TESTNET_ORDER_ENABLED',
    }:
        return ['unexpected_orders_without_order_lifecycle']
    if data['status'].startswith('PASS') and data['runner_exit_code'] != 0:
        return ['pass_with_nonzero_exit']
    return []


def main() -> int:
    paths = [Path(arg) for arg in sys.argv[1:]]
    if not paths:
        print("receipt_validator=NO_INPUT", file=sys.stderr)
        return 2
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            errors = validate(data)
        except (OSError, ValueError, TypeError, AttributeError):
            errors = ['unreadable_or_invalid_receipt']
        if errors:
            print(f"{path}:" + ';'.join(errors), file=sys.stderr)
            return 1
        print(f"receipt_valid={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
