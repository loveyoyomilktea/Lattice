"""RuntimeUniverse control boundary. Native Prepared alone is not L2 readiness.

No old runner imports, shadow member ledger, or caller-asserted retirement proof.
"""
from __future__ import annotations
import json
import re
from decimal import Decimal
from typing import Any

RUNTIME_UNIVERSE_SCHEMA = 'HOT_UNIVERSE_V1'


def decode_runtime_universe_manifest(strategy_id, backend_version, raw):
    payload = json.loads(bytes(raw).decode())
    if payload.get('schema') != RUNTIME_UNIVERSE_SCHEMA or payload.get('strategy_id') != strategy_id:
        raise ValueError('runtime universe manifest schema or strategy mismatch')
    version = payload.get('universe_version')
    if type(version) is not int or version < 0 or version != backend_version:
        raise ValueError('runtime universe manifest version invalid')
    if not isinstance(payload.get('members'), dict):
        raise ValueError('runtime universe manifest members invalid')
    return payload


class CacheProtectionCheckpoint:
    """Original Cache async mailbox; exact CAS ACK plus independent readback.

    This is request tracking only. Native Cache owns Redis connection and worker.
    """
    def __init__(self, cache, strategy_id):
        from nautilus_trader.common import Cache
        if type(cache) is not Cache:
            raise TypeError('original native Cache required')
        self.cache = cache
        self.strategy_id = strategy_id
        self.key = runtime_universe_manifest_key(strategy_id)
        self.confirmed_version = None
        self.pending = None
        self.restore_request_id = None

    def request_restore(self):
        if self.restore_request_id is None:
            self.restore_request_id = self.cache.request_protection_checkpoint_read(self.key, 5000)
        return self.restore_request_id

    def poll_restore(self):
        if self.restore_request_id is None:
            raise RuntimeError('restore must first be requested')
        observed = self.cache.poll_protection_checkpoint_read(self.restore_request_id)
        if observed == ('pending', None, None):
            return 'PENDING', None
        if observed == ('missing', None, None):
            self.restore_request_id = None
            return 'MISSING', None
        state, version, payload = observed
        if state != 'present' or type(version) is not int or type(payload) is not bytes:
            raise ValueError('runtime universe backend readback invalid')
        manifest = decode_runtime_universe_manifest(self.strategy_id, version, payload)
        self.confirmed_version = version
        self.restore_request_id = None
        # Safe declarative recovery evidence, never backend configuration/secrets.
        print(json.dumps(dict(event='runtime_universe_restore', key=self.key,
            universe_version=version, members=manifest['members']), sort_keys=True), flush=True)
        return 'PRESENT', manifest

    def request_write(self, version, *, runtime_payload):
        if self.pending is not None:
            if (version, runtime_payload) != (self.pending['version'], self.pending['payload']):
                raise ValueError('checkpoint intent changed while pending')
            return self.pending['write_id']
        if type(version) is not int or version <= (self.confirmed_version or 0):
            raise ValueError('checkpoint version must increase')
        event = json.dumps({'schema': RUNTIME_UNIVERSE_SCHEMA, 'strategy_id': self.strategy_id,
                            'universe_version': version}, sort_keys=True).encode()
        request_id = self.cache.request_protection_checkpoint(
            self.key, self.confirmed_version, version, runtime_payload, event, 5000)
        self.pending = dict(write_id=request_id, version=version, payload=runtime_payload)
        return request_id

    def poll_write(self):
        pending = self.pending
        if pending is None:
            raise RuntimeError('no pending checkpoint')
        if 'read_id' not in pending:
            written = self.cache.poll_protection_checkpoint(pending['write_id'])
            if written is None:
                return {'status': 'PENDING', 'backend_confirmed': False}
            if type(written) is not int or written != pending['version']:
                raise ValueError('native persistence write version mismatch')
            pending['read_id'] = self.cache.request_protection_checkpoint_read(self.key, 5000)
        observed = self.cache.poll_protection_checkpoint_read(pending['read_id'])
        if observed == ('pending', None, None):
            return {'status': 'PENDING', 'backend_confirmed': False}
        if observed != ('present', pending['version'], pending['payload']):
            raise ValueError('native persistence backend readback mismatch')
        self.confirmed_version = pending['version']
        self.pending = None
        return dict(status='CONFIRMED', backend_confirmed=True, key=self.key,
                    version=self.confirmed_version, native_write_barrier_confirmed=True)


class UniverseController:
    """Native owner orchestration; persistence and L2 proof are independent gates."""
    def __init__(self, runtime_universe):
        self.runtime_universe = runtime_universe
        self.strategy = self.node = self.native_handle = None
        self._bound_environment = None
        self.runtime_operations = {}
        self.origins = {}  # declarative metadata only; Rust owns state/epoch/version
        self.preload_symbols = [s for s, _, _, _ in runtime_universe.snapshot()["members"]]

    def bind(self, strategy, node):
        if self.strategy is not None:
            raise RuntimeError('controller already bound')
        if strategy.runtime_universe is not self.runtime_universe or strategy.controller is not self:
            raise ValueError('controller must share exact strategy RuntimeUniverse owner')
        environment = node.environment
        # Register here: fresh Python Rc wrappers cannot be compared with `is`.
        # A caller must not register elsewhere first; native duplicate registration
        # raises rather than allowing an unproven cross-node binding.
        node.add_strategy(strategy)
        self.preload_symbols = [str(iid).split(".")[0].removesuffix("-PERP")
                                for iid in strategy.instrument_ids]
        self.cache, self.portfolio = strategy.cache, strategy.portfolio
        self.strategy, self.node, self.native_handle = strategy, node, node.handle()
        self._bound_environment = environment
        self._subscription_ids = set(strategy.instrument_ids)
        self.checkpoint = CacheProtectionCheckpoint(self.cache, str(strategy.strategy_id))


    def start(self):
        """Request startup read, never write over an unread/missing manifest."""
        if self.strategy is None:
            raise RuntimeError('registered strategy/node binding required')
        if not getattr(self, '_started', False):
            self.checkpoint.request_restore()
            self._started = True
            self._restore_status = 'PENDING'
        return self.progress()

    def _checkpoint_ready(self):
        return (getattr(self, '_restore_status', None) in {'PRESENT', 'MISSING'}
                and self.checkpoint.pending is None
                and self.checkpoint.confirmed_version == self.runtime_universe.universe_version())

    def persistence_ready(self):
        """Checkpoint and native reconciliation gate for inactive reduction."""
        if not self._checkpoint_ready():
            return False
        inactive = [symbol for symbol, state, _, _ in self.runtime_universe.snapshot()['members']
                    if state in {'Paused', 'Draining', 'Recovery'}]
        if not inactive:
            return True
        try:
            scope = self._scope()
            receipts = self.native_handle.reconciliation_receipts()
            account = str(self.strategy.account_id)
            if not account or account == 'None' or not isinstance(receipts, dict) or not receipts:
                return False
            ids = scope['ids']
            if any(str(self._instrument_id(symbol)) not in ids for symbol in inactive):
                return False
            for client, row in receipts.items():
                if (not isinstance(row, dict) or row.get('phase') != 'STARTUP'
                        or row.get('status') != 'COMPLETE' or row.get('client_id') != client
                        or row.get('account_id') != account or row.get('session') != scope['session']
                        or row.get('scope_version') != scope['version'] or row.get('scope_mode') != 'Explicit'
                        or row.get('received') is not True or row.get('reports_complete') is not True
                        or row.get('coverage_complete') is not True or row.get('error')
                        or not row.get('native_query_source')
                        or type(row.get('requested_at_ns')) is not int or row['requested_at_ns'] <= 0
                        or type(row.get('received_at_ns')) is not int
                        or row['received_at_ns'] < row['requested_at_ns']
                        or len(row.get('expected_instruments', [])) != len(ids)
                        or set(row.get('expected_instruments', [])) != set(ids)
                        or len(row.get('queried_instruments', [])) != len(ids)
                        or set(row.get('queried_instruments', [])) != set(ids)
                        or not all(self._owned_position_report(row, str(self._instrument_id(symbol)))
                                   for symbol in inactive)):
                    return False
            return True
        except (AttributeError, TypeError, ValueError, RuntimeError, KeyError):
            return False

    def ready(self, symbol):
        """Additional planning AND dispatch gate; not a second member ledger."""
        return self._checkpoint_ready() and self.runtime_universe.admitted(symbol)

    def _persist(self):
        snapshot = self.runtime_universe.snapshot()
        members = {s: dict(state=state, member_epoch=e, member_version=v)
                   for s, state, e, v in snapshot['members']}
        for symbol, metadata in self.origins.items():
            if symbol in members:
                members[symbol].update(metadata)
        # Quantities are configuration intent, never a Python membership fact.
        for operation in self.runtime_operations.values():
            command = operation['command']
            if command.get('action') == 'add' and command['symbol'] in members:
                members[command['symbol']]['base_qty'] = command['base_qty']
        payload = json.loads(runtime_universe_manifest_payload(
            str(self.strategy.strategy_id), snapshot['universe_version'], members))
        payload['inflight_operation_ids'] = [key for key, value in self.runtime_operations.items()
                                            if value['receipt']['status'] not in {'COMPLETED', 'BLOCKED'}]
        self.checkpoint.request_write(snapshot['universe_version'], runtime_payload=json.dumps(
            payload, sort_keys=True, separators=(',', ':')).encode())

    def progress(self):
        if not getattr(self, '_started', False):
            raise RuntimeError('start must first be called')
        if self._restore_status == 'PENDING':
            state, manifest = self.checkpoint.poll_restore()
            if state == 'PENDING':
                return {'status': 'PENDING', 'phase': 'RESTORE'}
            if state == 'PRESENT':
                if not isinstance(manifest.get('members'), dict):
                    raise ValueError('invalid recovery manifest members')
                self._validate_static_scope(tuple(self._instrument_id(symbol)
                    for symbol, member in manifest['members'].items()
                    if isinstance(member, dict) and member.get('state') != 'Removed'))
                # restore must mutate the exact owner shared by strategy/service.
                _, origins = restore_runtime_universe_manifest(None, manifest,
                    list(getattr(self, 'preload_symbols', [])), owner=self.runtime_universe)
                self.origins = {symbol: {'base_qty': row['base_qty']}
                                for symbol, row in origins.items() if 'base_qty' in row}
                self.restored_operation_ids = tuple(manifest.get('inflight_operation_ids', []))
            elif any(state != 'Paused' for _, state, _, _ in self.runtime_universe.snapshot()['members']):
                raise RuntimeError('missing manifest requires all-Paused startup')
            elif not self.runtime_universe.snapshot()['members']:
                rows = [(symbol, 'Paused', 1, index)
                        for index, symbol in enumerate(self.preload_symbols, 1)]
                self.runtime_universe.restore(dict(schema_version=1,
                    universe_version=len(rows), members=rows))
            self._restore_status = state
            self._sync_members()
            self._auto_resume_pending = [symbol for symbol in self.preload_symbols
                if any(row[0] == symbol and row[1] in {'Paused', 'Recovery'}
                       for row in self.runtime_universe.snapshot()['members'])]
            self._resume_preloads()
            return {'status': state, 'phase': 'RESTORE'}
        if self.checkpoint.pending is not None:
            result = self.checkpoint.poll_write()
            if result.get('backend_confirmed'):
                for operation in self.runtime_operations.values():
                    if operation['receipt']['status'] == 'CHECKPOINT_PENDING':
                        operation['receipt'].update(status='COMPLETED', persistence=result)
            return result
        for operation in list(self.runtime_operations.values()):
            status = operation['receipt']['status']
            if status == 'SCOPE_PENDING':
                receipt = self.native_handle.reconciliation_scope_update_receipt(operation['scope_request_id'])
                if receipt and receipt.get('status') == 'Applied':
                    scope = self._scope()
                    if (receipt.get('operation_id') != operation['scope_request_id']
                            or receipt.get('session') != operation['old_scope']['session']
                            or receipt.get('old_version') != operation['old_scope']['version']
                            or receipt.get('new_version') != scope['version']
                            or set(scope['ids']) != set(operation['scope_ids'])):
                        raise ValueError('native scope update receipt mismatch')
                    self._prepare(operation)
                elif receipt and receipt.get('status') in {'Rejected', 'Blocked'}:
                    operation['receipt'].update(status='BLOCKED', blocked_reason=receipt)
            elif status == 'RECONCILING':
                self._poll_reconciliation(operation)
            elif status == 'RETIRING':
                self._poll_retirement(operation)
            if self.checkpoint.pending is not None:
                break
        if self.checkpoint.pending is None:
            self._resume_preloads()
        return {'status': 'IDLE', 'snapshot': self.runtime_universe.snapshot()}

    def _validate_static_scope(self, ids):
        configured = tuple(self.strategy.instrument_ids)
        self.strategy.validate_static_manifest(configured)
        if len(ids) != len(set(ids)) or not set(ids).issubset(configured):
            raise RuntimeError('static scope changes require safe stop and process restart')
        service = getattr(self.strategy, 'native_quote_owner', None)
        if service is not None and tuple(service.instrument_ids) != configured:
            raise RuntimeError('restored manifest instruments differ from static quote scope')

    def _sync_members(self, *, subscribe=False):
        """Derive routing from Rust state; subscription IDs track leases, not members."""
        rows = self.runtime_universe.snapshot()['members']
        ids = tuple(self._instrument_id(symbol) for symbol, state, _, _ in rows if state != 'Removed')
        self._validate_static_scope(ids)
        if subscribe:
            auxiliary = getattr(self, '_auxiliary_subscription_ids', set())
            for iid in ids:
                if iid not in auxiliary:
                    self.strategy.subscribe_mark_prices(iid)
                    self.strategy.subscribe_index_prices(iid)
                    self.strategy.subscribe_funding_rates(iid)
                    auxiliary.add(iid)
            self._auxiliary_subscription_ids = auxiliary
        self._subscription_ids = set(ids)


    def _resume_preloads(self):
        if not getattr(self, '_auto_resume_pending', None):
            return
        if any(op['receipt']['status'] not in {'COMPLETED', 'BLOCKED'}
               for op in self.runtime_operations.values()):
            return
        symbol = self._auto_resume_pending.pop(0)
        if self.runtime_universe.member_state(symbol) not in {'Paused', 'Recovery'}:
            return
        self.runtime_universe_command(dict(schema_version=RUNTIME_UNIVERSE_SCHEMA,
            action='resume', symbol=symbol, operation_id='startup-' + symbol + '-' +
            str(self.runtime_universe.universe_version()),
            expected_universe_version=self.runtime_universe.universe_version()))

    def _begin_retirement(self, operation):
        symbol = operation['command']['symbol']
        orders, positions = self._owned_counts(symbol)
        if orders or positions:
            raise ValueError('OWNED_CACHE_NONZERO')
        scope = self._scope()
        iid = str(self._instrument_id(symbol))
        if iid not in scope['ids']:
            raise ValueError('RETIREMENT_TARGET_OUTSIDE_SCOPE')
        operation.update(scope=scope, instrument_id=iid,
                         epoch=self.runtime_universe.member_epoch(symbol))
        iid_value = self._instrument_id(symbol)
        leases = getattr(self, '_subscription_ids', set())
        if iid_value in leases or iid_value in getattr(self.strategy, '_subscribed', set()):
            unsubscribe_status = getattr(self.strategy, 'unsubscribe_instrument_status', None)
            if callable(unsubscribe_status):
                unsubscribe_status(iid_value)
            self.strategy.unsubscribe_quotes(iid_value)
            self.strategy.unsubscribe_trades(iid_value)
            self.strategy.unsubscribe_book_deltas(iid_value)
            leases.discard(iid_value)
            # Keep the Strategy's native subscription lease tracker consistent.
            subscribed = getattr(self.strategy, '_subscribed', None)
            if subscribed is not None:
                subscribed.discard(iid_value)
        auxiliary = getattr(self, '_auxiliary_subscription_ids', set())
        if iid_value in auxiliary:
            self.strategy.unsubscribe_mark_prices(iid_value)
            self.strategy.unsubscribe_index_prices(iid_value)
            self.strategy.unsubscribe_funding_rates(iid_value)
            auxiliary.discard(iid_value)
        retirement_id = operation['command']['operation_id'] + ':retire'
        ids = [value for value in scope['ids'] if value != iid]
        self.native_handle.request_reconciliation_scope_retirement(ids, scope['version'], retirement_id)
        operation.update(retirement_id=retirement_id, target_ids=ids)
        operation['receipt']['status'] = 'RETIRING'

    def _poll_retirement(self, operation):
        scope, iid, epoch = operation['scope'], operation['instrument_id'], operation['epoch']
        symbol = operation['command']['symbol']
        if self.runtime_universe.member_epoch(symbol) != epoch:
            operation['receipt'].update(status='BLOCKED', blocked_reason='STALE_RETIREMENT_EPOCH')
            return
        receipt = self.native_handle.reconciliation_scope_retirement_receipt(operation['retirement_id'])
        if receipt is None:
            return
        if (receipt.get('operation_id') != operation['retirement_id']
                or receipt.get('session') != scope['session'] or receipt.get('scope_version') != scope['version']
                or receipt.get('targets') != [iid]
                or len(receipt.get('ids', [])) != len(operation['target_ids'])
                or set(receipt.get('ids', [])) != set(operation['target_ids'])):
            raise ValueError('native retirement receipt binding mismatch')
        operation['receipt']['native_retirement'] = receipt
        if receipt.get('status') in {'Blocked', 'Rejected'}:
            operation['receipt'].update(status='BLOCKED', blocked_reason=receipt.get('remaining_barriers'))
            return
        if receipt.get('status') != 'Applied' or receipt.get('remaining_barriers') != []:
            return
        remote = receipt.get('remote_receipts')
        discover = getattr(self.native_handle, 'reconciliation_receipts', None)
        clients = discover() if callable(discover) else {}
        if (not isinstance(remote, dict) or not clients or set(remote) != set(clients)
                or any(not isinstance(row, dict) or row.get('client_id') != client
                    or not row.get('account_id') or row.get('account_id') != clients[client].get('account_id')
                    or row.get('clean') is not True or row.get('reports_complete') is not True
                    or row.get('coverage_complete') is not True or not row.get('native_query_source')
                    or row.get('queried_instruments') != [iid] or row.get('error')
                    for client, row in remote.items())):
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_RETIREMENT_REMOTE_NOT_CLEAN')
            return
        actual = self._scope()
        if actual['session'] != scope['session'] or actual['version'] != scope['version'] + 1 or set(actual['ids']) != set(operation['target_ids']):
            raise ValueError('native retirement scope readback mismatch')
        # Account-wide native Cache readback must remain zero after publication.
        iid_value = self._instrument_id(symbol)
        if (self.cache.orders_open(instrument_id=iid_value)
                or self.cache.orders_inflight(instrument_id=iid_value)
                or self.cache.positions_open(instrument_id=iid_value)):
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_RETIREMENT_CACHE_NONZERO')
            return
        orders, positions = self._owned_counts(symbol)
        self.runtime_universe.remove_observed(symbol, orders, positions)
        self._sync_members()
        operation['receipt']['status'] = 'CHECKPOINT_PENDING'
        self._persist()

    def _progress_hot_membership_operations(self):
        return self.progress()

    def _instrument_id(self, symbol):
        from nautilus_trader.model import InstrumentId
        for iid in self.strategy.instrument_ids:
            if str(iid).split('.')[0].removesuffix('-PERP') == symbol:
                return iid
        return InstrumentId.from_str(symbol + '-PERP.BINANCE')

    def _scope(self):
        scope = self.native_handle.reconciliation_scope_snapshot()
        if (not isinstance(scope, dict) or scope.get('scope_mode') != 'Explicit'
                or type(scope.get('version')) is not int or not scope.get('session')
                or not isinstance(scope.get('ids'), list)
                or len(scope['ids']) != len(set(scope['ids']))):
            raise ValueError('exact native explicit scope/session required')
        import copy
        return copy.deepcopy(scope)

    def _prepare(self, operation):
        command = operation['command']
        symbol = command['symbol']
        scope = self._scope()
        iid = str(self._instrument_id(symbol))
        if iid not in scope['ids']:
            scope_id = command['operation_id'] + ':scope'
            operation.update(scope_request_id=scope_id, old_scope=scope,
                             scope_ids=scope['ids'] + [iid])
            self.native_handle.request_reconciliation_scope_update(operation['scope_ids'], scope['version'], scope_id)
            operation['receipt']['status'] = 'SCOPE_PENDING'
            return
        # Registration issues native subscriptions only; no data-plane business epoch.
        self._sync_members(subscribe=True)
        expected = dict(session=scope['session'], scope_version=scope['version'],
                        instrument_id=iid, membership_epoch=self.runtime_universe.member_epoch(symbol))
        import time
        operation.update(scope=scope, expected=expected, deadline=time.monotonic() + 10.0)
        instrument = self.cache.instrument(self._instrument_id(symbol))
        if instrument is None or str(instrument.id) != iid:
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_INSTRUMENT_METADATA_UNAVAILABLE')
            return
        request = getattr(self.native_handle, 'request_entry_preflight', None)
        discover = getattr(self.native_handle, 'reconciliation_receipts', None)
        if not callable(request) or not callable(discover):
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_RECONCILIATION_QUERY_UNAVAILABLE')
            return
        execution_clients = {str(client): row.get('account_id') for client, row in discover().items()}
        if (not execution_clients or any(not client or not isinstance(account, str) or not account
                or (getattr(self.strategy, 'account_id', None) is not None
                    and account != str(self.strategy.account_id))
                for client, account in execution_clients.items())):
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_EXECUTION_BINDING_MISMATCH')
            return
        operation['execution_clients'] = execution_clients
        self._cancel_owned_orders(symbol)
        operation['query_id'] = request(scope['version'])
        operation['receipt']['status'] = 'RECONCILING'

    def _owned_counts(self, symbol):
        iid = self._instrument_id(symbol)
        filters = dict(instrument_id=iid, strategy_id=self.strategy.strategy_id)
        orders = self.cache.orders_open(**filters)
        inflight = self.cache.orders_inflight(**filters)
        positions = self.cache.positions_open(**filters)
        return len({str(order.client_order_id) for order in (*orders, *inflight)}), len(positions)

    def _exposure_owned(self, symbol, accounts):
        """Account-wide Cache projection; never hide foreign state via strategy filters."""
        iid = self._instrument_id(symbol)
        account_ids = {account for _, account in accounts}
        rows = (*self.cache.orders_open(instrument_id=iid),
                *self.cache.orders_inflight(instrument_id=iid),
                *self.cache.positions_open(instrument_id=iid))
        return all(str(getattr(row, 'strategy_id', '')) == str(self.strategy.strategy_id)
                   and str(getattr(row, 'account_id', '')) in account_ids for row in rows)

    def _cancel_owned_orders(self, symbol):
        """Use registered original Strategy cancel; never flatten paused inventory."""
        iid = self._instrument_id(symbol)
        rows = (*self.cache.orders_open(instrument_id=iid),
                *self.cache.orders_inflight(instrument_id=iid))
        seen = set()
        for order in rows:
            if str(getattr(order, 'strategy_id', '')) != str(self.strategy.strategy_id):
                continue
            account = getattr(self.strategy, 'account_id', None)
            if account is None or str(getattr(order, 'account_id', '')) != str(account):
                raise ValueError('OWNED_ORDER_ACCOUNT_BINDING_REQUIRED')
            if str(order.client_order_id) not in seen:
                self.strategy.cancel_order(order.client_order_id)
                seen.add(str(order.client_order_id))

    def _owned_position_report(self, receipt, instrument_id):
        """Nonflat native reports are valid only with exact owned Cache netting."""
        rows = receipt.get('per_instrument')
        if not isinstance(rows, dict) or set(rows) != set(receipt.get('expected_instruments', [])):
            return False
        try:
            for iid, row in rows.items():
                if row.get('covered') is not True or row.get('query_error') or row.get('order_reports') != []:
                    return False
                positions = self.cache.positions_open(instrument_id=self._instrument_id(
                    iid.split('.')[0].removesuffix('-PERP')))
                if any(str(p.strategy_id) != str(self.strategy.strategy_id)
                       or str(p.account_id) != receipt.get('account_id') for p in positions):
                    return False
                local = sum((Decimal(str(p.signed_qty)) for p in positions), Decimal(0))
                remote = sum((Decimal(str(p['signed_decimal_qty']))
                              for p in row['position_reports']), Decimal(0))
                if not remote.is_finite() or local != remote:
                    return False
            return instrument_id in rows
        except (KeyError, AttributeError, TypeError, ValueError, ArithmeticError):
            return False

    def _poll_reconciliation(self, operation):
        import time
        if time.monotonic() >= operation.get('deadline', float('inf')):
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_PREPARATION_EXPIRED')
            return
        expected = operation['expected']
        if (self._scope() != operation['scope']
                or self.runtime_universe.member_epoch(operation['command']['symbol']) != expected['membership_epoch']):
            operation['receipt'].update(status='BLOCKED', blocked_reason='STALE_NATIVE_RECONCILIATION_BINDING')
            return
        receipts = self.native_handle.entry_preflight_receipts()
        if not receipts or any(r.get('request_id') != operation['query_id'] for r in receipts.values()):
            return
        accounts = set(operation['execution_clients'].items())
        clean = set(receipts) == {client for client, _ in accounts} and all(
            r.get('schema_version') == 2 and r.get('phase') == 'PRE_ENTRY'
            and r.get('session') == expected['session']
            and r.get('scope_version') == expected['scope_version']
            and r.get('scope_mode') == 'Explicit'
            and isinstance(r.get('expected_instruments'), list)
            and all(isinstance(iid, str) for iid in r['expected_instruments'])
            and len(r['expected_instruments']) == len(operation['scope']['ids'])
            and set(r['expected_instruments']) == set(operation['scope']['ids'])
            and (r.get('clean') is True or self._owned_position_report(r, expected['instrument_id']))
            and r.get('received') is True and r.get('reports_complete') is True
            and r.get('coverage_complete') is True and not r.get('error')
            and (client, r.get('account_id')) in accounts
            for client, r in receipts.items())
        if not clean:
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_RECONCILIATION_NOT_CLEAN',
                                        reconciliation=receipts)
            return
        symbol = operation['command']['symbol']
        orders, positions = self._owned_counts(symbol)
        if orders:
            # Native cancel callbacks must drain before a new fresh proof is issued.
            self._cancel_owned_orders(symbol)
            operation['query_id'] = self.native_handle.request_entry_preflight(expected['scope_version'])
            return
        if not self._exposure_owned(symbol, accounts):
            operation['receipt'].update(status='BLOCKED', blocked_reason='FOREIGN_OR_UNKNOWN_EXPOSURE')
            return
        if (symbol not in self.preload_symbols
                or (hasattr(self, '_subscription_ids') and self._instrument_id(symbol) not in self._subscription_ids)):
            self._sync_members(subscribe=True)
        else:
            self._sync_members()
        instrument = self.cache.instrument(self._instrument_id(symbol))
        from nautilus_trader.common import Environment
        sandbox = self._bound_environment == Environment.SANDBOX
        iid = expected['instrument_id']
        diagnostics = []
        missing_simulated = False
        if instrument is None or str(instrument.id) != iid:
            diagnostics.append({'reason': 'CACHE_INSTRUMENT_MISMATCH', 'instrument_id': iid})
        for client, row in receipts.items():
            if sandbox:
                metadata_map = row.get('instrument_simulated_metadata')
                if metadata_map is None or (isinstance(metadata_map, dict) and iid not in metadata_map):
                    missing_simulated = True
                    continue
                metadata = metadata_map.get(iid) if isinstance(metadata_map, dict) else None
                metadata = metadata if isinstance(metadata, dict) else {}
                requested, observed, sampled = (row.get('requested_at_ns'), row.get('observed_at_ns'),
                                                metadata.get('observed_at_ns'))
                try:
                    rates = [Decimal(str(metadata[key])) for key in ('maker_rate', 'taker_rate')]
                    cache_rates = [Decimal(str(getattr(instrument, key)))
                                   for key in ('maker_fee', 'taker_fee')]
                    rates_valid = (all(value.is_finite() and 0 <= value < 1 for value in rates)
                                   and rates == cache_rates)
                except (KeyError, AttributeError, TypeError, ValueError, ArithmeticError):
                    rates_valid = False
                # The outer preflight binds scope/request; this session identifies the
                # sandbox execution client and is not the preflight session. Native
                # only emits the static snapshot after comparing Cache and engine.
                prepared_fields = {'receipt_id', 'metadata_generation'}
                present = prepared_fields.intersection(metadata)
                proof_shape_valid = (not present or (present == prepared_fields
                    and isinstance(metadata['receipt_id'], str) and bool(metadata['receipt_id'].strip())
                    and type(metadata['metadata_generation']) is int and metadata['metadata_generation'] > 0))
                valid = (metadata.get('source') == 'SANDBOX_SIMULATED'
                    and metadata.get('account_id') == row['account_id']
                    and metadata.get('instrument_id') == iid
                    and metadata.get('fee_model') == 'MakerTakerFeeModel'
                    and metadata.get('production_authenticated') is False
                    and rates_valid and proof_shape_valid
                    and isinstance(metadata.get('session_id'), str) and bool(metadata['session_id'].strip())
                    and all(type(value) is int and value > 0 for value in (requested, sampled, observed))
                    and requested <= sampled <= observed)
                reason = 'SANDBOX_SIMULATED_METADATA_INVALID'
            else:
                readiness = row.get('instrument_commission_readiness')
                metadata_map = row.get('instrument_commission_metadata')
                metadata = metadata_map.get(iid) if isinstance(metadata_map, dict) else None
                valid = (isinstance(readiness, dict) and readiness.get(iid) is True
                    and isinstance(metadata, dict) and metadata.get('account_id') == row['account_id'])
                reason = 'COMMISSION_METADATA_INVALID'
            if not valid:
                diagnostics.append({'client_id': client, 'instrument_id': iid, 'reason': reason})
        if (sandbox and missing_simulated and not diagnostics
                and all(row.get('clean') is True for row in receipts.values())):
            if time.monotonic() >= operation['deadline']:
                operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_PREPARATION_EXPIRED')
                return
            operation['query_id'] = self.native_handle.request_entry_preflight(expected['scope_version'])
            return
        if missing_simulated:
            diagnostics.append({'instrument_id': iid, 'reason': 'SANDBOX_SIMULATED_METADATA_MISSING'})
        metadata_valid = not diagnostics
        if not metadata_valid:
            operation['receipt'].update(status='BLOCKED', blocked_reason='NATIVE_INSTRUMENT_METADATA_UNAVAILABLE',
                                        metadata_diagnostics=diagnostics)
            return
        reconciliation_clean = clean and orders == 0
        if self.runtime_universe.member_state(symbol) == 'Paused':
            self.runtime_universe.resume(symbol, metadata_valid, reconciliation_clean)
        else:
            self.runtime_universe.activate(symbol, metadata_valid and reconciliation_clean)
        self._sync_members()
        operation['receipt'].update(status='CHECKPOINT_PENDING', reconciliation=receipts)
        self._persist()

    def _hot_membership_command(self, command):
        return self.runtime_universe_command(command)

    def runtime_universe_command(self, command):
        command = validate_runtime_universe_command(command)
        if command.get('action') == 'status':
            if 'operation_id' in command:
                operation = self.runtime_operations.get(command['operation_id'])
                if operation is None:
                    raise ValueError('unknown operation_id')
                return dict(operation['receipt'])
            return dict(schema_version=RUNTIME_UNIVERSE_SCHEMA,
                        snapshot=self.runtime_universe.snapshot(),
                        restore_status=getattr(self, '_restore_status', 'NOT_STARTED'))
        if getattr(self, '_restore_status', None) not in {'PRESENT', 'MISSING'}:
            raise RuntimeError('startup restore must complete before commands')
        operation_id = command['operation_id']
        previous = self.runtime_operations.get(operation_id)
        if previous:
            if previous['command'] != command:
                raise ValueError('operation_id reused with different intent')
            return dict(previous['receipt'])
        if self.checkpoint.pending is not None:
            raise RuntimeError('checkpoint pending; progress before next mutation')
        if command['action'] == 'stop':
            raise ValueError('stop belongs to runner lifecycle, not universe membership')
        if command.get('expected_universe_version') != self.runtime_universe.universe_version():
            raise ValueError('stale expected_universe_version')
        action, symbol = command['action'], command.get('symbol')
        receipt = dict(schema_version=RUNTIME_UNIVERSE_SCHEMA, operation_id=operation_id,
                       action=action, symbol=symbol, status='ACCEPTED')
        operation = dict(command=command, receipt=receipt)
        owner = self.runtime_universe
        if action == 'pause':
            owner.pause(symbol)
            self._cancel_owned_orders(symbol)
        elif action == 'drain':
            owner.begin_drain(symbol)
            self._cancel_owned_orders(symbol)
        elif action == 'add':
            owner.add_cold(symbol)
            owner.set_warming(symbol)
            self.origins[symbol] = {'base_qty': command['base_qty']}
        elif action == 'resume':
            if owner.member_state(symbol) not in {'Paused', 'Recovery'}:
                raise ValueError('resume requires Paused or Recovery')
        elif action == 'remove':
            if owner.member_state(symbol) != 'Draining':
                raise ValueError('remove requires Draining')
            try:
                self._begin_retirement(operation)
            except (AttributeError, ValueError, RuntimeError) as exc:
                receipt.update(status='BLOCKED', blocked_reason=str(exc))
        else:
            raise ValueError('unsupported controller action')
        self.runtime_operations[operation_id] = operation
        if action in {'add', 'resume'}:
            try:
                self._prepare(operation)
            except (AttributeError, ValueError, RuntimeError) as exc:
                receipt.update(status='BLOCKED', blocked_reason=str(exc))
        if action in {'pause', 'drain', 'add'}:
            if action != 'add':
                receipt['status'] = 'CHECKPOINT_PENDING'
            self._persist()
        receipt['universe_version'] = owner.universe_version()
        return dict(receipt)



def initialize_runtime_universe(native: Any, symbols: list[str],
                                initial_active_symbols: list[str] | None = None) -> Any:
    """Set Rust permits before node creation; preload and admission are distinct."""
    selected = [] if initial_active_symbols is None else initial_active_symbols
    if (not isinstance(selected, list) or len(set(selected)) != len(selected)
            or any(symbol not in symbols for symbol in selected)):
        raise ValueError("initial Active symbols must be a unique subset of preload symbols")
    if selected:
        raise ValueError("bootstrap must remain Paused; resume through canonical control")
    if (not isinstance(symbols, list) or not symbols or len(symbols) != len(set(symbols))
            or any(not isinstance(s, str) or re.fullmatch(r"[A-Z0-9_]+", s) is None for s in symbols)):
        raise ValueError("explicit unique native symbols required")
    # Empty native owner permits same-instance restore before initial preload.
    return native.RuntimeUniverse.from_snapshot({
        "schema_version": 1, "universe_version": 0, "members": []})


def restore_runtime_universe_manifest(native: Any, manifest: dict[str, Any],
                                       preload_symbols: list[str], *, owner=None) -> tuple[Any, dict[str, dict[str, Any]]]:
    if manifest.get("schema") != RUNTIME_UNIVERSE_SCHEMA or type(manifest.get("universe_version")) is not int:
        raise ValueError("invalid runtime universe recovery manifest")
    if not isinstance(manifest.get("members"), dict):
        raise ValueError("invalid recovery manifest members")
    rows = []
    origins = {}
    for symbol, member in manifest["members"].items():
        if not isinstance(symbol, str) or not symbol or not isinstance(member, dict):
            raise ValueError("invalid recovery manifest members")
        state = member.get("state")
        if state not in {"Cold", "Warming", "Active", "Paused", "Draining", "Recovery", "Removed"}:
            raise ValueError("invalid recovery member state")
        epoch = member.get("member_epoch")
        if type(epoch) is not int or epoch <= 0:
            raise ValueError("invalid recovery member epoch")
        version = member.get("member_version")
        if type(version) is not int or version <= 0:
            raise ValueError("invalid recovery member version")
        if symbol not in preload_symbols and state != "Removed":
            quantity = member.get("base_qty")
            try:
                valid_quantity = isinstance(quantity, str) and Decimal(quantity).is_finite() and Decimal(quantity) > 0
            except (ValueError, ArithmeticError):
                valid_quantity = False
            if not valid_quantity:
                raise ValueError("outside-config recovery member requires explicit positive quantity")
        rows.append((symbol, state, epoch, version))
        origins[symbol] = dict(member)
    snapshot = {"schema_version": 1, "universe_version": manifest["universe_version"], "members": rows}
    if owner is None:
        owner = native.RuntimeUniverse.from_snapshot(snapshot)
    else:
        owner.restore(snapshot)
    return owner, origins


def runtime_universe_manifest_key(strategy_id: str) -> str:
    if not strategy_id:
        raise ValueError("runtime universe strategy_id must be non-empty")
    return f"lattice:runtime_universe:{RUNTIME_UNIVERSE_SCHEMA}:{strategy_id}:snapshot"


def runtime_universe_manifest_payload(
    strategy_id: str,
    universe_version: int,
    members: dict[str, dict[str, Any]],
    *, router_snapshot: dict[str, Any] | None = None,
) -> bytes:
    if not strategy_id or universe_version < 0:
        raise ValueError("invalid runtime universe manifest identity")
    normalized = {
        "schema": RUNTIME_UNIVERSE_SCHEMA,
        "strategy_id": strategy_id,
        "universe_version": universe_version,
        "members": members,
    }
    if router_snapshot is not None:
        normalized["router_snapshot"] = router_snapshot
    return json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()


def validate_runtime_universe_command(command: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(command, dict) or command.get("schema_version") != RUNTIME_UNIVERSE_SCHEMA:
        raise ValueError("schema_version HOT_UNIVERSE_V1 required")
    action = command.get("action")
    if action == "set_leverage":
        raise ValueError("leverage is not a universe-controller action")
    required = {"schema_version", "action"}
    if action != "status" or "operation_id" in command:
        required.add("operation_id")
    if action in {"stop"}:
        pass
    elif action in {"add", "pause", "resume", "drain", "remove"}:
        required |= {"symbol", "expected_universe_version"}
        if action == "add":
            required.add("base_qty")
            if "quote_parameters" in command:
                raise ValueError("static quote_parameters are legacy-only; canonical hot-add inherits global gamma policy")
            raw = command.get("base_qty")
            if not isinstance(raw, str) or re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw) is None or Decimal(raw) <= 0:
                raise ValueError("add requires explicit positive decimal base_qty")
        if type(command.get("expected_universe_version")) is not int or command["expected_universe_version"] < 0:
            raise ValueError("expected_universe_version must be a nonnegative integer")
        if not isinstance(command.get("symbol"), str) or re.fullmatch(r"[A-Z0-9_]+", command["symbol"]) is None:
            raise ValueError("explicit native symbol required")
    elif action != "status":
        raise ValueError("unsupported hot membership action")
    if action == "status":
        selectors = set(command) & {"snapshot_id", "page", "diagnostic"}
        if selectors:
            if "operation_id" in command:
                raise ValueError("status selectors conflict with operation_id")
            if "snapshot_id" in selectors:
                if selectors != {"snapshot_id", "page"} or not isinstance(command["snapshot_id"], str) or re.fullmatch(r"[a-f0-9]{32}", command["snapshot_id"]) is None:
                    raise ValueError("snapshot_id requires page and valid snapshot identity")
                if type(command["page"]) is not int or command["page"] < 0:
                    raise ValueError("page must be a nonnegative integer")
            elif selectors != {"diagnostic"} or not isinstance(command["diagnostic"], str) or re.fullmatch(r"(?:[A-Z0-9_]+|operation:[A-Za-z0-9_.:-]{1,128}|recovery:[A-Z0-9_]+|stop)", command["diagnostic"]) is None:
                raise ValueError("invalid diagnostic selector")
            required |= selectors
    if set(command) != required:
        raise ValueError("runtime command fields mismatch")
    if "operation_id" in required and (not isinstance(command.get("operation_id"), str) or re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", command["operation_id"]) is None):
        raise ValueError("invalid operation_id")
    return dict(command)
