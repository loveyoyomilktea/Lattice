#!/usr/bin/env python3
"""Bounded socket observer for an already-running canonical owner.

Classification: orchestration_readback_only (explicit operator intents only).
The evidence records transport replies, never venue or lifecycle acceptance.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.runtime_universe_command import send_command, read_status


def positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError('finite positive seconds required')
    return seconds


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--socket', type=Path, required=True)
    parser.add_argument('--phase', choices=['G1', 'G2'], required=True)
    parser.add_argument('--evidence-dir', type=Path, required=True)
    parser.add_argument('--seconds', type=positive_seconds, required=True,
                        help='observation deadline; final stop has its own explicit bound')
    parser.add_argument('--command-timeout-seconds', type=positive_seconds, required=True)
    parser.add_argument('--stop-timeout-seconds', type=positive_seconds, required=True)
    parser.add_argument('--stop-operation-id', required=True)
    parser.add_argument('--operation-json', type=Path,
                        help='explicit JSON list of already-authorized operations')
    args = parser.parse_args(argv)
    args.evidence_dir.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    deadline = started + args.seconds
    summary = {'phase': args.phase, 'remote_terminal_clean': None,
               'native_local_counts': 'UNAVAILABLE_FROM_STATUS',
               'quote_observations': 'UNAVAILABLE_FROM_STATUS',
               'observation_seconds': args.seconds, 'poll_interval_seconds': 10,
               'stop_timeout_seconds': args.stop_timeout_seconds,
               'outcome': 'OBSERVED', 'stop_attempted': False}

    def write(name, value):
        (args.evidence_dir / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')

    def request(action, **kwargs):
        record = {'action': action, 'elapsed_seconds': time.monotonic() - started, **kwargs}
        try:
            timeout = args.stop_timeout_seconds if action == 'stop' else min(
                args.command_timeout_seconds, deadline - time.monotonic())
            if timeout <= 0:
                raise TimeoutError('observation deadline reached')
            reply = read_status(args.socket, timeout=timeout) if action == 'status' else send_command(args.socket, action, timeout=timeout, **kwargs)
            record['reply'] = reply
            if not isinstance(reply, dict):
                raise ValueError('runtime response must be a JSON object')
            if 'error' in reply:
                raise ValueError('runtime command returned error')
            receipts = [reply]
            if isinstance(reply.get('operations'), dict):
                receipts.extend(reply['operations'].values())
            if any(isinstance(receipt, dict) and (
                    str(receipt.get('status', '')).upper() in {'BLOCKED', 'FAILED', 'REJECTED'}
                    or receipt.get('error')) for receipt in receipts):
                raise ValueError('runtime reported blocked/failed/rejected operation')
            if action == 'status' and (type(reply.get('universe_version')) is not int
                                       or reply['universe_version'] < 0):
                raise ValueError('global status requires nonnegative integer universe_version')
            return reply
        except Exception as exc:
            record['error_type'] = type(exc).__name__
            raise
        finally:
            with (args.evidence_dir / 'commands.jsonl').open('a') as handle:
                handle.write(json.dumps(record, sort_keys=True, default=str) + '\n')

    try:
        initial = request('status')
        write('initial_status.json', initial)
        summary['preexisting_members'] = initial.get('members') if isinstance(initial, dict) else None
        summary['initial_active'] = initial.get('active_symbols') if isinstance(initial, dict) else None
        if args.phase == 'G2' and args.operation_json is not None:
            raise ValueError('G2 accepts status/stop only; operation JSON prohibited')
        if args.phase == 'G1' and args.operation_json is not None:
            operations = json.loads(args.operation_json.read_text(encoding='utf-8'))
            if not isinstance(operations, list):
                raise ValueError('operation JSON must be an explicit list')
            operation_ids = [item.get('operation_id') for item in operations if isinstance(item, dict)]
            if len(operation_ids) != len(set(operation_ids)):
                raise ValueError('operation_id values must be unique')
            write('operation_request.json', operations)
            for index, item in enumerate(operations):
                if not isinstance(item, dict) or item.get('action') not in {'add', 'drain', 'remove'}:
                    raise ValueError('G1 permits explicit add/drain/remove operations only')
                # Retirement remains native-owned; status supplies fresh local preconditions.
                operation_id = item.get('operation_id')
                symbol = item.get('symbol')
                expected_version = item.get('expected_universe_version')
                if not isinstance(operation_id, str) or not isinstance(symbol, str) \
                        or type(expected_version) is not int:
                    raise ValueError('operation requires operation_id, symbol, expected_universe_version')
                kwargs = {'operation_id': operation_id, 'symbol': symbol,
                          'expected_version': expected_version}
                allowed = {'action', 'operation_id', 'symbol', 'expected_universe_version'}
                if item['action'] == 'add':
                    allowed |= {'base_qty'}
                if set(item) != allowed:
                    raise ValueError('exact operation fields required')
                if item['action'] == 'add':
                    if not isinstance(item.get('base_qty'), str):
                        raise ValueError('add requires explicit base_qty')
                    # Canonical admission inherits the existing policy snapshot;
                    # retired per-symbol quote overrides must not be injected.
                    kwargs.update(base_qty=item['base_qty'])
                fresh = request('status')
                write(f'status_before_{index:04d}.json', fresh)
                if type(fresh.get('universe_version')) is not int or fresh['universe_version'] != expected_version:
                    raise ValueError('explicit expected version conflicts with fresh status')
                if item['action'] == 'remove':
                    member = fresh.get('members', {}).get(symbol, {})
                    if fresh.get('complete') is not True or any(
                        member.get(group, {}).get(key) != 0
                        for group in ('account_counts', 'owned_counts')
                        for key in ('orders_open', 'positions_open', 'orders_inflight')):
                        raise ValueError('flatremove requires complete fresh account/owned triple-zero')
                request(item['action'], **kwargs)
                fresh = request('status')
                write(f'status_after_{index:04d}.json', fresh)
        while time.monotonic() < deadline:
            time.sleep(min(10, max(0, deadline - time.monotonic())))
            if time.monotonic() < deadline:
                request('status')
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(outcome='BLOCKED', error_type=type(exc).__name__)
    finally:
        summary['stop_attempted'] = True
        try:
            summary['stop_reply'] = request('stop', operation_id=args.stop_operation_id)
        except Exception as exc:
            summary.update(outcome='BLOCKED', stop_error_type=type(exc).__name__)
        summary['elapsed_seconds'] = time.monotonic() - started
        write('summary.json', summary)
    print(json.dumps(summary, sort_keys=True))
    return int(summary['outcome'] == 'BLOCKED')


if __name__ == '__main__':
    raise SystemExit(main())
