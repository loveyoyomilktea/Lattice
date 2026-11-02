#!/usr/bin/env python3
"""Send a local RuntimeUniverse command; never creates an execution client."""
import argparse
import json
import os
from pathlib import Path
import socket
import tempfile


def send_command(path: Path, action: str, symbol: str | None = None, *, timeout: float = 2.0,
                 operation_id: str | None = None, expected_version: int | None = None,
                 base_qty: str | None = None, quote_parameters_json: Path | None = None,
                 snapshot_id: str | None = None, page: int | None = None,
                 diagnostic: str | None = None) -> dict:
    path = Path(path).resolve()
    if action != 'status' and any(v is not None for v in (snapshot_id, page, diagnostic)):
        raise ValueError('snapshot/page/diagnostic apply only to status')
    if action not in {'pause', 'resume', 'add', 'drain', 'remove', 'status', 'stop'} or timeout <= 0:
        raise ValueError('explicit action and positive timeout required')
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from strategies.universe_controller import validate_runtime_universe_command
    command = {'schema_version': 'HOT_UNIVERSE_V1', 'action': action}
    if operation_id is not None:
        command['operation_id'] = operation_id
    if action not in {'status', 'stop'}:
        command.update(symbol=symbol, expected_universe_version=expected_version)
    elif symbol is not None or expected_version is not None or base_qty is not None:
        raise ValueError('status/stop accept only operation_id')
    if action == 'add':
        command['base_qty'] = base_qty
        if quote_parameters_json is not None:
            with Path(quote_parameters_json).open(encoding='utf-8') as handle:
                command['quote_parameters'] = json.load(handle)
    elif base_qty is not None or quote_parameters_json is not None:
        raise ValueError('base_qty and quote_parameters_json apply only to add')
    if action == 'status':
        for key, value in [('snapshot_id', snapshot_id), ('page', page), ('diagnostic', diagnostic)]:
            if value is not None:
                command[key] = value
    command = validate_runtime_universe_command(command)
    if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        raise ValueError('runtime socket must be owner-only')
    with tempfile.TemporaryDirectory(prefix='lattice-command-') as directory:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
            local = str(Path(directory) / 'reply.sock')
            client.bind(local)
            os.chmod(local, 0o600)
            client.settimeout(timeout)
            client.sendto(json.dumps(command).encode(), str(path))
            response, ancillary, flags, address = client.recvmsg(65535)
            if flags & socket.MSG_TRUNC:
                raise ValueError('truncated runtime response')
            if address != str(path):
                raise ValueError('unexpected runtime response source')
            return json.loads(response)


def assemble_status_pages(pages: list[dict]) -> dict:
    if not pages or any('error' in p for p in pages):
        raise ValueError('status snapshot unavailable')
    first = pages[0]
    total = first.get('page_count')
    if type(total) is not int or total < 1 or total != len(pages):
        raise ValueError('missing status pages')
    import hashlib
    members, operations, recovery, active = {}, {}, {}, []
    for index, row in enumerate(pages):
        if (row.get('page') != index or row.get('page_count') != total
            or any(row.get(k) != first.get(k) for k in
                   ('snapshot_id', 'universe_version', 'captured_at_ns', 'member_count'))
            or not isinstance(row.get('members'), dict)
            or set(members) & set(row['members'])):
            raise ValueError('mixed or duplicate status snapshot')
        members.update(row['members'])
        if set(operations) & set(row.get('operations', {})) or set(recovery) & set(row.get('runtime_recovery', {})):
            raise ValueError('duplicate status progress')
        operations.update(row.get('operations', {}))
        recovery.update(row.get('runtime_recovery', {}))
        active.extend(row.get('active_symbols', []))
    if type(first.get('member_count')) is not int or len(members) != first['member_count']:
        raise ValueError('status member coverage mismatch')
    if first.get('sha256') is not None:
        if any(row.get('sha256') != first['sha256'] for row in pages):
            raise ValueError('mixed status digest')
        combined = {'members': members, 'operations': operations, 'runtime_recovery': recovery, 'active_symbols': active}
        raw = json.dumps(combined, sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(raw).hexdigest() != first['sha256']:
            raise ValueError('status digest mismatch')
        if len(operations) != first.get('operation_count') or len(recovery) != first.get('recovery_count'):
            raise ValueError('status progress coverage mismatch')
    return {**first, 'members': members, 'operations': operations, 'runtime_recovery': recovery,
            'active_symbols': active, 'complete': True, 'assembled_page_count': total}


def read_status(path: Path, *, timeout: float = 2.0, diagnostic: str | None = None) -> dict:
    import base64
    import hashlib
    import time
    deadline = time.monotonic() + timeout
    first = send_command(path, 'status', timeout=timeout, diagnostic=diagnostic)
    if 'error' in first:
        raise ValueError(first['error'])
    total = first.get('page_count')
    if type(total) is not int or not 1 <= total <= 4096 or not first.get('snapshot_id'):
        raise ValueError('invalid status snapshot envelope')
    pages = [first]
    for index in range(1, total):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('status snapshot deadline')
        row = send_command(path, 'status', timeout=remaining,
                           snapshot_id=first['snapshot_id'], page=index)
        if 'error' in row:
            raise ValueError(row['error'])
        pages.append(row)
    if diagnostic is None:
        return assemble_status_pages(pages)
    chunks = []
    for index, row in enumerate(pages):
        if (row.get('page') != index or row.get('page_count') != total
            or any(row.get(k) != first.get(k) for k in ('snapshot_id', 'sha256', 'encoding'))
            or row.get('encoding') != 'base64'):
            raise ValueError('mixed diagnostic snapshot')
        chunks.append(base64.b64decode(row['chunk'], validate=True))
    raw = b''.join(chunks)
    if hashlib.sha256(raw).hexdigest() != first.get('sha256'):
        raise ValueError('diagnostic digest mismatch')
    return json.loads(raw)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--socket', type=Path, required=True, help='path printed by the canonical LiveNode')
    parser.add_argument('action', choices=['pause', 'resume', 'add', 'drain', 'remove', 'status', 'stop'])
    parser.add_argument('symbol', nargs='?')
    parser.add_argument('--operation-id')
    parser.add_argument('--expected-version', type=int)
    parser.add_argument('--base-qty')

    parser.add_argument('--quote-parameters-json', type=Path,
                        help='JSON file containing exact per-symbol gamma/kappa provenance')
    parser.add_argument('--diagnostic', help='Read-only symbol/operation/recovery diagnostic selector')
    parser.add_argument('--timeout', type=float, default=2.0)
    args = parser.parse_args()
    try:
        quote_options = {}
        if args.quote_parameters_json is not None:
            quote_options['quote_parameters_json'] = args.quote_parameters_json
        if args.diagnostic is not None and args.action != 'status':
            raise ValueError('diagnostic applies only to status')
        if args.action == 'status' and args.operation_id is None:
            reply = read_status(args.socket, timeout=args.timeout, diagnostic=args.diagnostic)
        else:
            reply = send_command(args.socket, args.action, args.symbol, timeout=args.timeout,
                operation_id=args.operation_id, expected_version=args.expected_version,
                base_qty=args.base_qty, **quote_options)
    except (OSError, ValueError) as exc:
        print(json.dumps({'error': str(exc)}))
        return 1
    print(json.dumps(reply, sort_keys=True))
    return int('error' in reply)


if __name__ == '__main__':
    raise SystemExit(main())
