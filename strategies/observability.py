"""Read-only, bounded status contract for the existing control socket.

No server, trading authority, shadow order ledger, or cleanup implementation.
Callbacks must be wired by the native strategy owner after service observation.
"""
from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping
from decimal import Decimal

from runtime_support.bounded_event_sink import BoundedEventSink
from runtime_support.continuous_references import pin_command_inputs, release_terminal_reference

PENDING = 'PENDING'


def _read_error(code, error):
    error_type = type(error).__name__
    logging.warning('%s type=%s', code, error_type)
    return {'status': PENDING, 'reason': code,
            'error': {'classification': code, 'type': error_type}}


def create_event_sink(path, *, capacity=1024, max_file_bytes=512 * 1024 * 1024,
                      max_files=3, max_event_bytes=65536):
    """Construct (do not start) the existing single writer and reference tracker."""
    if type(max_files) is not int or not 1 <= max_files <= 3:
        raise ValueError('at most three data segments including active')
    return BoundedEventSink(path, capacity=capacity, segment_policy='ROLLING_RECENT',
                            max_file_bytes=max_file_bytes, max_files=max_files,
                            max_event_bytes=max_event_bytes)


def _json_value(value, depth=0):
    """Detach bounded data only; do not serialize arbitrary native object reprs."""
    if depth > 8:
        return PENDING
    if value is None:
        return PENDING
    if isinstance(value, (str, bool, int)):
        return value if not isinstance(value, str) or len(value) <= 2048 else value[:2048]
    if isinstance(value, float):
        return value if math.isfinite(value) else PENDING
    if isinstance(value, Decimal):
        return str(value) if value.is_finite() else PENDING
    if isinstance(value, Mapping):
        if len(value) > 256:
            return {'status': PENDING, 'reason': 'STATUS_COLLECTION_LIMIT'}
        return {str(k): _json_value(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        if len(value) > 256:
            return {'status': PENDING, 'reason': 'STATUS_COLLECTION_LIMIT'}
        return [_json_value(v, depth + 1) for v in value]
    # Native value types have stable display/enum contracts; never stringify an
    # arbitrary owner, Cache, order, or exception (potential unbounded repr).
    if type(value).__module__.startswith('nautilus_trader.model'):
        name = getattr(value, 'name', None)
        if isinstance(name, str):
            return name[:2048]
        if type(value).__name__ in {
            'InstrumentId', 'ClientOrderId', 'PositionId', 'StrategyId',
            'AccountId', 'VenueOrderId', 'Price', 'Quantity', 'Money', 'Currency',
        }:
            return str(value)[:2048]
    return PENDING


class Observability:
    """Snapshot NT Cache, existing service estimates, and controller read status.

    Accepted/fill counters count delivered callbacks, not reconstructed executions.
    SIM counts come exclusively from native attribution.snapshot(False).
    Missing readers/attributes remain PENDING, never a synthetic numeric zero.
    Call status on the owner's event loop; this does not claim an atomic snapshot
    across native owners. Parent may publish its detached result via its socket.
    """
    def __init__(self, *, instrument_ids, cache, service, controller, sink=None,
                 strategy_id=None, max_status_bytes=65535):
        self.instrument_ids = tuple(instrument_ids)
        if len(self.instrument_ids) > 256 or len(set(self.instrument_ids)) != len(self.instrument_ids):
            raise ValueError('bounded unique instrument_ids required')
        if type(max_status_bytes) is not int or max_status_bytes < 256:
            raise ValueError('max_status_bytes must be at least 256')
        self.cache, self.service, self.controller = cache, service, controller
        self.sink, self.strategy_id = sink, strategy_id
        self.max_status_bytes = max_status_bytes
        self._accepted = self._fills = 0
        self._callbacks = {iid: {} for iid in self.instrument_ids}

    def _current_ids(self):
        ids = tuple(getattr(self.service, 'instrument_ids', self.instrument_ids))
        if len(ids) > 256 or len(set(ids)) != len(ids):
            raise ValueError('bounded unique service instrument_ids required')
        return ids

    def _enqueue(self, event, payload, *, symbol=None):
        if self.sink is None:
            return False
        return self.sink.enqueue('lifecycle', {'event': event, **payload}, symbol=symbol)

    def _enqueue_status(self, payload):
        # Observation is expendable; never fall back to critical admission.
        enqueue = getattr(self.sink, 'enqueue_diagnostic', None)
        return enqueue('status', {'event': 'status', **payload}) if callable(enqueue) else False

    def observe_readiness(self, instrument_id, reason):
        if instrument_id not in self._current_ids():
            raise ValueError('foreign readiness instrument')
        return self._enqueue('readiness', {'instrument_id': str(instrument_id),
                                          'reason': _json_value(reason)},
                             symbol=str(instrument_id))

    def pin_dispatch(self, order, *, snapshot, admission):
        """Pin consumed immutable inputs before original native submit/modify.

        The caller records ``evidence_ref:<token>`` in the initial OrderFactory
        tags (preallocate its client_order_id), not a Python order ledger. A
        token is queue acceptance, NOT append/fsync; failed admission denies
        dispatch and existing pins remain conservatively retained.
        """
        if self.sink is None or self.sink.fail_closed:
            raise RuntimeError('command evidence unavailable; dispatch denied')
        iid = order.instrument_id
        if iid not in self._current_ids():
            raise ValueError('foreign dispatch instrument')
        token = self.sink.enqueue_pinned('lifecycle', {
            'event': 'command_consumed_inputs', 'order_id': str(order.client_order_id),
            'snapshot': snapshot, 'admission': admission,
        }, reference_id=str(order.client_order_id), symbol=str(iid))
        if token is None:
            raise RuntimeError('command evidence rejected; dispatch denied')
        return token

    def poll_retirement(self, request_id):
        """Existing owner supplies its request ID; no synthetic native fence."""
        if self.sink is None:
            return False
        return self.sink.release_native_retirement(self.cache, request_id)

    def _observe(self, event, kind):
        iid = event.instrument_id
        if iid not in self._current_ids():
            raise ValueError('foreign callback instrument')
        timestamp = int(event.ts_event)
        # Read-only callback counters, not service membership or an order ledger.
        callbacks = self._callbacks.setdefault(iid, {})
        callbacks[kind] = timestamp
        count_key = 'accepted_count' if kind == 'accepted' else 'fill_count'
        callbacks[count_key] = callbacks.get(count_key, 0) + 1
        if kind == 'accepted':
            self._accepted += 1
        else:
            self._fills += 1
        return self._enqueue(kind, {
            'instrument_id': str(iid), 'ts_event': timestamp,
            'order_id': _json_value(getattr(event, 'client_order_id', None)),
            **({field: _json_value(getattr(event, field, None))
                for field in ('last_qty', 'last_px', 'trade_id', 'commission')}
               if kind == 'fill' else {}),
        }, symbol=str(iid))

    def observe_accepted(self, event):
        self._observe(event, 'accepted')

    def observe_fill(self, event):
        self._observe(event, 'fill')

    def _cache_rows(self, name, iid, fields):
        reader = getattr(self.cache, name, None)
        if not callable(reader):
            return {'status': PENDING, 'reason': 'CACHE_API_UNAVAILABLE'}
        kwargs = {'instrument_id': iid}
        if self.strategy_id is not None:
            kwargs['strategy_id'] = self.strategy_id
        try:
            rows = reader(**kwargs)
            if rows is None:
                return {'status': PENDING, 'reason': 'CACHE_RESULT_UNAVAILABLE'}
            return [{field: _json_value(getattr(row, field, None)) for field in fields}
                    for row in rows]
        except (RuntimeError, ValueError, TypeError, AttributeError) as error:
            return _read_error('CACHE_READ_FAILED', error)

    def _market_data(self, iid):
        result = {}
        for field, method in (('quote_count', 'quote_count'), ('trade_count', 'trade_count'),
                              ('trading_status', 'instrument_status')):
            reader = getattr(self.cache, method, None)
            try:
                value = reader(iid) if callable(reader) else None
                if field == 'trading_status' and value is not None:
                    value = getattr(value, 'action', None)
                result[field] = _json_value(value)
            except (RuntimeError, ValueError, TypeError, AttributeError) as error:
                result[field] = _read_error('CACHE_MARKET_DATA_FAILED', error)
        # No native L2 count getter exists in this binding; do not invent one.
        result['l2_count'] = PENDING
        return result

    def _readiness(self, iid):
        strategy = getattr(self.service, '_strategy', None)
        reasons = getattr(strategy, 'readiness_reasons', {})
        reason = reasons.get(iid) if isinstance(reasons, Mapping) else None
        return {'status': 'OBSERVED' if reason is not None else PENDING,
                'reason': reason or 'MEMBER_READINESS_UNAVAILABLE'}

    def _snapshot(self, *, diagnostic_symbol=None):
        attribution = getattr(self.service, 'attribution', None)
        reader = getattr(attribution, 'snapshot', None)
        sim = {'status': PENDING, 'reason': 'NATIVE_SIM_UNAVAILABLE', 'loaded': False}
        if callable(reader):
            try:
                data = reader(False)
                sim = {'status': 'OBSERVED', 'loaded': True,
                       'snapshot': data if diagnostic_symbol is not None else _json_value(data)}
            except (RuntimeError, ValueError, TypeError, AttributeError) as error:
                sim = {**_read_error('NATIVE_SIM_SNAPSHOT_UNAVAILABLE', error), 'loaded': True}
        observations = getattr(self.service, '_observations', {})
        instruments = []
        for iid in self._current_ids():
            if diagnostic_symbol is not None and str(iid).split('-')[0].split('.')[0] != diagnostic_symbol:
                continue
            instruments.append({
                'instrument_id': str(iid), 'callbacks': {k: v for k, v in self._callbacks.get(iid, {}).items()
                    if not k.endswith('_count')},
                'market_data': self._market_data(iid), 'readiness': self._readiness(iid),
                'orders': self._cache_rows('orders_open', iid,
                    ('client_order_id', 'status', 'side', 'price', 'quantity', 'leaves_qty')),
                'positions': self._cache_rows('positions_open', iid,
                    ('id', 'side', 'quantity', 'signed_qty', 'unrealized_pnl')),
                'estimate': ((observations.get(iid, PENDING) if diagnostic_symbol is not None
                              else _json_value(observations.get(iid)))
                             if isinstance(observations, Mapping) else PENDING),
            })
        controller = {'status': PENDING, 'reason': 'CONTROLLER_API_UNAVAILABLE'}
        reader = getattr(self.controller, 'runtime_universe_command', None)
        if callable(reader):
            try:
                value = reader({'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status'})
                controller = value if diagnostic_symbol is not None else _json_value(value)
            except (RuntimeError, ValueError, TypeError, AttributeError) as error:
                controller = _read_error('CONTROLLER_READ_FAILED', error)
        native = sim.get('snapshot')
        sim_fills = PENDING
        if isinstance(native, dict):
            nested = native.get('native_sim')
            sim_fills = native.get('fill_updates',
                nested.get('fill_updates', PENDING) if isinstance(nested, dict) else PENDING)
        return {'contract': 'OBSERVABILITY_V1', 'instruments': instruments,
                'controller': controller, 'native_sim': sim,
                'counters': {'accepted_callbacks': self._accepted, 'fill_callbacks': self._fills,
                             'sim_fills': sim_fills},
                'sink': self.sink.snapshot() if self.sink is not None else PENDING}

    def compact_status(self):
        """Scalar monitor surface; histories and native owner graphs stay diagnostic-only."""
        def scalars(value):
            if not isinstance(value, Mapping):
                return PENDING
            return {str(k): _json_value(v) for k, v in value.items()
                    if v is not None and isinstance(v, (str, bool, int, float, Decimal))}

        def count(name, iid):
            reader = getattr(self.cache, name, None)
            if not callable(reader):
                return PENDING
            kwargs = {'instrument_id': iid}
            if self.strategy_id is not None:
                kwargs['strategy_id'] = self.strategy_id
            try:
                rows = reader(**kwargs)
                return len(rows) if rows is not None else PENDING
            except (RuntimeError, ValueError, TypeError, AttributeError) as error:
                return _read_error('CACHE_READ_FAILED', error)

        sim = {'status': PENDING, 'reason': 'NATIVE_SIM_UNAVAILABLE', 'loaded': False}
        reader = getattr(getattr(self.service, 'attribution', None), 'snapshot', None)
        sim_fills = PENDING
        if callable(reader):
            try:
                data = reader(False)
                sim = {'status': 'OBSERVED', 'loaded': True, **scalars(data)}
                nested = data.get('native_sim', {})
                if isinstance(nested, Mapping):
                    sim['metrics'] = scalars(nested)
                sim_fills = data.get('fill_updates', nested.get('fill_updates', PENDING)
                    if isinstance(nested, Mapping) else PENDING)
            except (RuntimeError, ValueError, TypeError, AttributeError) as error:
                sim = {**_read_error('NATIVE_SIM_SNAPSHOT_UNAVAILABLE', error), 'loaded': True}
        observations = getattr(self.service, '_observations', {})
        instruments = []
        for iid in self._current_ids():
            callbacks = self._callbacks.get(iid, {})
            instruments.append({'instrument_id': str(iid),
                'accepted_callbacks': callbacks.get('accepted_count', 0),
                'fill_callbacks': callbacks.get('fill_count', 0),
                'callbacks': {k: v for k, v in callbacks.items() if not k.endswith('_count')},
                'market_data': self._market_data(iid), 'readiness': self._readiness(iid),
                'open_order_count': count('orders_open', iid),
                'open_position_count': count('positions_open', iid),
                'estimate': scalars(observations.get(iid)) if isinstance(observations, Mapping) else PENDING})
        result = {'contract': 'OBSERVABILITY_V1', 'instruments': instruments,
            'native_sim': sim, 'counters': {'accepted_callbacks': self._accepted,
                'fill_callbacks': self._fills, 'sim_fills': _json_value(sim_fills)},
            'sink': scalars(self.sink.snapshot()) if self.sink is not None else PENDING}
        self._enqueue_status({'accepted_callbacks': self._accepted,
            'fill_callbacks': self._fills, 'instrument_count': len(instruments)})
        return _json_value(result)

    def status_json(self):
        snapshot = _json_value(self._snapshot())
        raw = json.dumps(snapshot, separators=(',', ':'), allow_nan=False)
        if len(raw.encode()) > self.max_status_bytes:
            snapshot = {'contract': 'OBSERVABILITY_V1', 'status': PENDING,
                        'reason': 'STATUS_BYTE_LIMIT'}
            raw = json.dumps(snapshot, separators=(',', ':'))
        # Persist only bounded scalar monitor counters. Full diagnostics remain
        # on the read-only socket; repeating 20 model snapshots in the lifecycle
        # stream would amplify payloads and falsely exhaust critical admission.
        self._enqueue_status({
            'accepted_callbacks': self._accepted, 'fill_callbacks': self._fills,
            'instrument_count': len(self._current_ids()),
        })
        return raw

    def status(self):
        """Detached bounded JSON-compatible status for existing socket responses."""
        return json.loads(self.status_json())
