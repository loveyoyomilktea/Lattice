"""Offline schema fixtures only: these are NOT Production/activation evidence."""
from copy import deepcopy
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("receipt_validator", ROOT / "tools/receipt_validator.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def source_receipt():
    return {
        "schema": "CONSTRUCTION_RECEIPT_V1", "run_id": "offline-fixture",
        "stage": "S0", "q_level": "Q0", "environment": "OFFLINE",
        "status": "SOURCE_LOCAL_ACCEPTED",
        "source_status": "PASS", "loaded_status": "NOT_EXERCISED",
        "production_status": "NOT_EXERCISED", "recovery_status": "NOT_EXERCISED",
        "source": {"parent_revision": "b6bff3a5", "contract_version": "V1",
                   "owner": "tools/receipt_validator.py", "caller": "validate"},
        "tests": [{"phase": "GREEN", "command": "python -m pytest",
                   "started_at": "2026-10-20T14:00:00Z", "ended_at": "2026-10-20T14:00:01Z",
                   "exit_code": 0, "passed": 1, "failed": 0, "skipped": 0}],
        "runner_exit_code": 0, "actual_process_exit_code": 0,
        "orders_submitted": 0, "venue_requests": 0,
        "request_budget": 10,
        "scope": {"symbols": [], "allowed_actions": []},
        "required_predicates": [], "runtime_predicates": [], "activation": [],
    }


def test_source_local_acceptance_needs_no_future_commit():
    assert validator.validate(source_receipt()) == []


@pytest.mark.parametrize("field,value", [
    ("production_status", "PASS"), ("venue_requests", 1),
    ("orders_submitted", 1), ("q_level", "Q9"),
    ("actual_process_exit_code", None), ("runner_exit_code", True),
])
def test_source_receipt_rejects_unsupported_claims(field, value):
    data = source_receipt()
    data[field] = value
    assert validator.validate(data)


@pytest.mark.parametrize("field,value", [("passed", -1), ("failed", 1), ("exit_code", 2), ("skipped", True)])
def test_green_test_counts_and_real_exit_are_required(field, value):
    data = source_receipt()
    data["tests"][0][field] = value
    assert validator.validate(data)


NODES = (
    'CLOSED_SNAPSHOT', 'OPEN_REQUESTED', 'OPEN_EFFECTIVE', 'EVIDENCE_CAPTURED',
    'REVOKE_REQUESTED', 'REVOKE_EFFECTIVE', 'TERMINAL_OBSERVED', 'RESTORED_CLOSED',
)


def delivered_receipt():
    data = source_receipt()
    data.update(q_level='Q2', environment='PRODUCTION', status='DELIVERED_AT_Q2',
                loaded_status='PASS', production_status='PASS', recovery_status='PASS',
                orders_submitted=1, venue_requests=1,
                scope={'symbols': ['BTCUSDT'], 'allowed_actions': ['readback', 'maker_open', 'cancel_owned']},
                artifact={'import_path': '/fixture/native.so', 'sha256': 'a' * 64,
                          'functional_probe': 'PASS', 'input_revision': 'b6bff3a5'},
                required_predicates=['venue_ack'],
                runtime_predicates=[{'name': 'venue_ack', 'status': 'PASS', 'q_level': 'Q2',
                                     'source': 'VENUE', 'event_ids': ['ack-1']}],
                events=[{'id': 'event-1', 'kind': 'order_submitted', 'source': 'NATIVE',
                         'symbol': 'BTCUSDT', 'action': 'maker_open'},
                        {'id': 'ack-1', 'kind': 'venue_ack', 'source': 'VENUE',
                         'symbol': 'BTCUSDT', 'action': 'maker_open'}],
                requests=[{'id': 'request-1', 'source': 'NATIVE', 'action': 'maker_open',
                           'symbol': 'BTCUSDT', 'started_at': '2026-10-20T14:00:02Z',
                           'ended_at': '2026-10-20T14:00:03Z'}])
    data['activation'] = [
        {'node': name, 'run_id': data['run_id'], 'q_level': 'Q2',
         'wall_time': f'2026-10-20T14:00:{i:02d}Z', 'monotonic_ns': i,
         'monotonic_epoch': 'process-1', 'snapshot': {}}
        for i, name in enumerate(NODES)
    ]
    a = data['activation']
    a[0]['snapshot'] = {'trading_enabled': False, 'active_lease': None,
                        'nontrading_config_hash': 'unchanged'}
    a[1]['snapshot'] = {'scope': deepcopy(data['scope']), 'expires_at': '2026-10-20T14:01:00Z'}
    a[2]['snapshot'] = {'source': 'NATIVE', 'readback_id': 'native-open', 'effective': True,
                        'orders_enabled': True, 'scope': deepcopy(data['scope'])}
    a[5]['snapshot'] = {'source': 'NATIVE', 'readback_id': 'native-revoke',
                        'new_risk_permitted': False, 'queued_candidates_invalidated': True}
    a[6]['snapshot'] = {
        'local': {'source': 'NATIVE', 'snapshot_id': 'local-1', 'orders_open': 0,
                  'positions_open': 0, 'orders_inflight': 0},
        'remote': {'source': 'NATIVE', 'readback_id': 'remote-1', 'orders_open': 0,
                   'positions_open': 0, 'unresolved_request_ids': []},
    }
    a[7]['snapshot'] = {'trading_enabled': False, 'active_lease': None,
                        'network_requests_permitted': False, 'native_lease_valid': False,
                        'process_stopped': True, 'connections_closed': True,
                        'nontrading_config_hash': 'unchanged'}
    return data


@pytest.mark.parametrize('q,action,accepted', [
    ('Q2', 'cancel_owned', True), ('Q2', 'cancel', False),
    ('Q2', 'target_update', False), ('Q3', 'target_update', True),
    ('Q4', 'target_update', True),
])
def test_review_action_schema_matches_lease(q, action, accepted):
    d = delivered_receipt()
    d.update(q_level=q, status='DELIVERED_AT_' + q)
    d['scope']['allowed_actions'] = ['readback', 'maker_open', action]
    for r in d['requests'] + d['events']:
        r['action'] = action
    for node in d['activation']:
        node['q_level'] = q
    for i in (1, 2):
        d['activation'][i]['snapshot']['scope'] = deepcopy(d['scope'])
    d['runtime_predicates'][0]['q_level'] = q
    assert (validator.validate(d) == []) is accepted


def test_eight_node_schema_accepts_scoped_production_orders():
    assert validator.validate(delivered_receipt()) == []


@pytest.mark.parametrize('mutation', [
    'missing_node', 'node_order', 'wall_rollback', 'naive_time', 'same_epoch_rollback',
    'config_effective', 'missing_revoke', 'restore_trading', 'restore_config',
    'remote_inflight', 'missing_local', 'missing_event', 'local_event',
    'wrong_predicate_q', 'missing_predicate', 'wrong_scope', 'count_mismatch',
    'exit_mismatch', 'nonzero_exit', 'q1_orders', 'q2_multisymbol',
    'action_outside_scope', 'missing_loaded_probe', 'wrong_delivery_q',
    'fixture_evidence', 'expiry_before_effective', 'run_mismatch', 'residue',
])
def test_delivery_rejects_false_evidence(mutation):
    d = delivered_receipt()
    a = d['activation']
    if mutation == 'missing_node': a.pop(2)
    elif mutation == 'node_order': a[2], a[3] = a[3], a[2]
    elif mutation == 'wall_rollback': a[3]['wall_time'] = a[0]['wall_time']
    elif mutation == 'naive_time': a[0]['wall_time'] = '2026-10-20T14:00:00'
    elif mutation == 'same_epoch_rollback': a[4]['monotonic_ns'] = 0
    elif mutation == 'config_effective': a[2]['snapshot']['source'] = 'CONFIG'
    elif mutation == 'missing_revoke': a[5]['snapshot']['new_risk_permitted'] = True
    elif mutation == 'restore_trading': a[7]['snapshot']['trading_enabled'] = True
    elif mutation == 'restore_config': a[7]['snapshot']['nontrading_config_hash'] = 'changed'
    elif mutation == 'remote_inflight': a[6]['snapshot']['remote']['orders_inflight'] = 0
    elif mutation == 'missing_local': del a[6]['snapshot']['local']
    elif mutation == 'missing_event': d['events'] = []
    elif mutation == 'local_event': d['runtime_predicates'][0]['source'] = 'LOCAL'
    elif mutation == 'wrong_predicate_q': d['runtime_predicates'][0]['q_level'] = 'Q1'
    elif mutation == 'missing_predicate': d['runtime_predicates'] = []
    elif mutation == 'wrong_scope': d['events'][0]['symbol'] = 'ETHUSDT'
    elif mutation == 'count_mismatch': d['venue_requests'] = 2
    elif mutation == 'exit_mismatch': d['actual_process_exit_code'] = 1
    elif mutation == 'nonzero_exit': d.update(runner_exit_code=1, actual_process_exit_code=1)
    elif mutation == 'q1_orders': d['q_level'] = 'Q1'
    elif mutation == 'q2_multisymbol': d['scope']['symbols'].append('ETHUSDT')
    elif mutation == 'action_outside_scope': d['requests'][0]['action'] = 'transfer'
    elif mutation == 'missing_loaded_probe': del d['artifact']['functional_probe']
    elif mutation == 'wrong_delivery_q': d['status'] = 'DELIVERED_AT_Q3'
    elif mutation == 'fixture_evidence': d['evidence_kind'] = 'LOCAL_FIXTURE'
    elif mutation == 'expiry_before_effective': a[1]['snapshot']['expires_at'] = a[1]['wall_time']
    elif mutation == 'run_mismatch': a[3]['run_id'] = 'another-run'
    elif mutation == 'residue': a[6]['snapshot']['remote']['unresolved_request_ids'] = ['unknown']
    assert validator.validate(d), mutation


@pytest.mark.parametrize('action,start,end,accepted', [
    ('maker_open', '04', '04', False),
    ('maker_open', '05', '06', False),
    ('maker_open', '03', '05', True),  # already in flight at withdrawal
    ('maker_open', '08', '09', False),
    ('cancel_owned', '05', '06', True),
    ('exact_close', '05', '06', True),
    ('stop_reduce', '05', '06', True),
    ('readback', '06', '07', True),
    ('readback', '07', '07', False),
    ('cancel_owned', '06', '08', False),
    ('cancel_owned', '06', '05', False),
])
def test_review_request_withdrawal_and_closed_bounds(action, start, end, accepted):
    d = delivered_receipt()
    if action not in d['scope']['allowed_actions']:
        d['scope']['allowed_actions'].append(action)
    for i in (1, 2):
        d['activation'][i]['snapshot']['scope'] = deepcopy(d['scope'])
    d['requests'][0].update(action=action, started_at=f'2026-10-20T14:00:{start}Z',
                            ended_at=f'2026-10-20T14:00:{end}Z')
    assert (validator.validate(d) == []) is accepted


@pytest.mark.parametrize('mutation', ['early_permission', 'cleanup_deadline', 'expiry', 'long_lease'])
def test_review_request_earlier_permission_and_finite_recovery(mutation):
    d = delivered_receipt()
    if mutation == 'early_permission':
        d['activation'][3]['snapshot']['new_risk_permitted'] = False
        d['requests'][0].update(started_at='2026-10-20T14:00:03Z',
                                ended_at='2026-10-20T14:00:04Z')
    elif mutation == 'long_lease':
        d['activation'][1]['snapshot']['expires_at'] = '2026-10-22T14:00:00Z'
    else:
        d['requests'][0].update(action='cancel_owned', started_at='2026-10-20T14:00:05Z',
                                ended_at='2026-10-20T14:00:06Z')
        key = 'cleanup_deadline' if mutation == 'cleanup_deadline' else 'expires_at'
        d['activation'][1]['snapshot'][key] = '2026-10-20T14:00:05Z'
    assert validator.validate(d)


def test_monotonic_restart_is_not_cross_epoch_subtraction():
    d = delivered_receipt()
    for i, node in enumerate(d['activation'][4:]):
        node.update(monotonic_epoch='process-2', monotonic_ns=i)
    assert validator.validate(d) == []


def test_partial_failed_activation_can_record_missing_nodes_without_delivery():
    d = delivered_receipt()
    d.update(status='PARTIAL', production_status='PARTIAL', recovery_status='FAILED')
    d['activation'] = d['activation'][:2]
    d.update(events=[], requests=[], orders_submitted=0, venue_requests=0)
    assert validator.validate(d) == []


def q1_receipt():
    d = delivered_receipt()
    d.update(q_level='Q1', status='DELIVERED_AT_Q1', orders_submitted=0,
             scope={'symbols': ['BTCUSDT'], 'allowed_actions': ['readback']})
    d['events'] = [dict(id='event-1', kind='readback', source='VENUE',
                        symbol='BTCUSDT', action='readback')]
    d['runtime_predicates'][0].update(name='readback', event_ids=['event-1'])
    d['required_predicates'] = ['readback']
    d['requests'][0]['action'] = 'readback'
    d['runtime_predicates'][0]['q_level'] = 'Q1'
    for node in d['activation']:
        node['q_level'] = 'Q1'
    d['activation'][1]['snapshot']['scope'] = deepcopy(d['scope'])
    d['activation'][2]['snapshot'].update(scope=deepcopy(d['scope']), orders_enabled=False)
    return d


def test_q1_read_only_delivery():
    assert validator.validate(q1_receipt()) == []


@pytest.mark.parametrize('mutation', [
    'loaded_without_artifact', 'unknown_axis', 'source_failed', 'exit_mismatch',
    'test_time_rollback', 'no_green_tests', 'invalid_phase', 'q1_partial_orders',
    'partial_scope_violation', 'epoch_reuse', 'duplicate_event', 'missing_epoch',
    'empty_identity', 'green_zero_passed', 'request_negative_count',
])
def test_layers_and_partial_receipts_do_not_bypass_contract(mutation):
    d = source_receipt()
    if mutation == 'loaded_without_artifact': d['loaded_status'] = 'PASS'
    elif mutation == 'unknown_axis': d['recovery_status'] = 'SURE'
    elif mutation == 'source_failed': d['source_status'] = 'FAILED'
    elif mutation == 'exit_mismatch': d['actual_process_exit_code'] = 3
    elif mutation == 'test_time_rollback': d['tests'][0]['ended_at'] = '2026-10-20T13:00:00Z'
    elif mutation == 'no_green_tests': d['tests'][0]['phase'] = 'RED'
    elif mutation == 'invalid_phase': d['tests'][0]['phase'] = 'OTHER'
    elif mutation == 'q1_partial_orders':
        d = q1_receipt()
        d.update(status='PARTIAL', production_status='PARTIAL', orders_submitted=1)
    elif mutation == 'partial_scope_violation':
        d = delivered_receipt()
        d.update(status='PARTIAL', production_status='PARTIAL')
        d['requests'][0]['symbol'] = 'ETHUSDT'
    elif mutation == 'epoch_reuse':
        d = delivered_receipt()
        d['activation'][3]['monotonic_epoch'] = 'process-2'
    elif mutation == 'duplicate_event':
        d = delivered_receipt()
        d['events'].append(deepcopy(d['events'][0]))
    elif mutation == 'missing_epoch':
        d = delivered_receipt()
        del d['activation'][0]['monotonic_epoch']
    elif mutation == 'empty_identity': d['run_id'] = ''
    elif mutation == 'green_zero_passed': d['tests'][0]['passed'] = 0
    elif mutation == 'request_negative_count': d['venue_requests'] = -1
    assert validator.validate(d), mutation


@pytest.mark.parametrize('kind', ['unrelated_observation', 'readback', 'order_submitted'])
def test_review_predicate_requires_matching_event_kind(kind):
    d = delivered_receipt()
    d['events'][1]['kind'] = kind
    if kind == 'order_submitted':
        d['events'][1]['source'] = 'NATIVE'
        d['orders_submitted'] = 2
    assert 'required_runtime_event_unobserved:venue_ack' in validator.validate(d)


@pytest.mark.parametrize('name,action,accepted', [
    ('readback', 'signed_read', False), ('venue_ack', 'readback', False),
    ('readback', 'readback', True), ('signed_read', 'signed_read', True),
])
def test_review_q1_native_predicate_matches_request_action(name, action, accepted):
    d = q1_receipt()
    d['scope']['allowed_actions'].append('signed_read')
    for i in (1, 2):
        d['activation'][i]['snapshot']['scope'] = deepcopy(d['scope'])
    d['events'] = []
    d['required_predicates'] = [name]
    d['runtime_predicates'][0].update(name=name, source='NATIVE', event_ids=['request-1'])
    d['requests'][0]['action'] = action
    assert (validator.validate(d) == []) is accepted


def test_native_submission_is_not_venue_ack():
    d = delivered_receipt()
    d['required_predicates'] = ['venue_ack']
    d['runtime_predicates'][0]['name'] = 'venue_ack'
    d['runtime_predicates'][0]['event_ids'] = ['event-1']
    assert validator.validate(d)


def test_q1_can_use_native_readback_without_order_event():
    d = q1_receipt()
    d['events'] = []
    d['runtime_predicates'][0].update(source='NATIVE', event_ids=['request-1'])
    assert validator.validate(d) == []


@pytest.mark.parametrize('mutation', ['request_span', 'request_before_open', 'budget', 'expiry',
                                      'invalid_status', 'skip_only'])
def test_review_safety_edges(mutation):
    d = delivered_receipt()
    if mutation == 'request_span': d['requests'][0]['ended_at'] = '2026-10-20T13:00:00Z'
    elif mutation == 'request_before_open': d['requests'][0]['started_at'] = '2026-10-20T13:00:00Z'
    elif mutation == 'budget': d['request_budget'] = 0
    elif mutation == 'expiry': d['requests'][0]['ended_at'] = '2026-10-20T15:00:00Z'
    elif mutation == 'invalid_status':
        d = source_receipt()
        d['status'] = 'whatever'
    elif mutation == 'skip_only':
        d = source_receipt()
        d['tests'][0].update(passed=0, skipped=10)
    assert validator.validate(d), mutation


def test_cli_uses_new_schema_without_relaxing_legacy(tmp_path):
    import json
    import subprocess
    import sys
    path = tmp_path / 'receipt.json'
    path.write_text(json.dumps(source_receipt()))
    result = subprocess.run([sys.executable, str(ROOT / 'tools/receipt_validator.py'), str(path)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    path.write_text('{bad json')
    result = subprocess.run([sys.executable, str(ROOT / 'tools/receipt_validator.py'), str(path)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert 'Traceback' not in result.stderr


def test_legacy_rules_remain_unchanged():
    data = dict.fromkeys(validator.REQUIRED, "legacy")
    data.update(orders_submitted=1, environment="PRODUCTION", status="PASS", runner_exit_code=0)
    assert validator.validate(data) == ["unexpected_orders_without_order_lifecycle"]
    data["environment"] = "TESTNET_ORDER_LIFECYCLE"
    assert validator.validate(data) == []
    data["runner_exit_code"] = 1
    assert validator.validate(data) == ["pass_with_nonzero_exit"]
