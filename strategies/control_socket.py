"""Owner-only local control transport; the reader never touches native owners.

Datagrams match tools/runtime_universe_command.py; JSON lines are accepted.
Lifecycle commands are bounded requests, not a second lifecycle/state ledger.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import queue
import socket
import threading
import time


class _Transport:
    """Detached reader state: no handler, RuntimeIO, strategy, or native owners."""
    def __init__(self, requests, stop):
        self._requests, self._stop = requests, stop
        self._socket = None
        self._snapshot = b'{"status":"PENDING"}'
        self.last_transport_error = None

    def record_error(self, code, exc):
        # Do not retain exception/traceback or expose paths, payloads, or secrets.
        kind = ('OSError' if isinstance(exc, OSError) else
                'TypeError' if isinstance(exc, TypeError) else 'ValueError')
        if type(exc) is FileNotFoundError:
            kind = 'FileNotFoundError'
        self.last_transport_error = f'{code}:{kind}'
        logging.getLogger(__name__).warning('%s', self.last_transport_error)

    def _reply(self, address, payload):
        try:
            raw = payload if isinstance(payload, bytes) else json.dumps(payload, allow_nan=False).encode()
            if len(raw) > 65500:
                raw = b'{"error":"RESPONSE_BYTE_LIMIT"}'
            self._socket.sendto(raw + b'\n', address)
        except (OSError, TypeError, ValueError) as exc:
            self.record_error('CONTROL_REPLY_FAILED', exc)

    def _read(self):
        while not self._stop.is_set():
            try:
                raw, _, flags, address = self._socket.recvmsg(65535)
            except socket.timeout:
                continue
            except OSError as exc:
                self.record_error('CONTROL_READ_FAILED', exc)
                return
            if not address:
                continue
            try:
                if flags & socket.MSG_TRUNC:
                    raise ValueError
                command = json.loads(raw)
                if not isinstance(command, dict):
                    raise ValueError
                if command.get('action') == 'status' and not any(
                    key in command for key in ('operation_id', 'diagnostic', 'snapshot_id', 'page')
                ):
                    self._reply(address, self._snapshot)
                else:
                    self._requests.put_nowait((command, address))
            except (ValueError, UnicodeError):
                self._reply(address, {'error': 'INVALID_REQUEST'})
            except queue.Full:
                self._reply(address, {'error': 'CONTROL_QUEUE_FULL'})


class ControlSocket:
    def __init__(self, path, handler, *, capacity=128):
        self.path = Path(path)
        self.handler = handler
        self._requests = queue.Queue(maxsize=capacity)
        self._snapshot = b'{"status":"PENDING"}'
        self._stop = threading.Event()
        self._socket = self._thread = None
        self._owner = threading.get_ident()
        self._transport = _Transport(self._requests, self._stop)

    @property
    def pending_count(self):
        return self._requests.qsize()

    def publish(self, snapshot):
        raw = json.dumps(snapshot, allow_nan=False, separators=(',', ':')).encode()
        if len(raw) > 65500:
            raw = b'{"status":"PENDING","reason":"STATUS_BYTE_LIMIT"}'
        self._snapshot = raw
        self._transport._snapshot = raw

    def start(self):
        if self._socket is not None:
            raise RuntimeError('control socket is single-use')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            sock.bind(str(self.path))  # Never unlink another session's socket.
            os.chmod(self.path, 0o600)
            sock.settimeout(.1)
        except BaseException:
            sock.close()
            raise
        self._socket = sock
        self._transport._socket = sock
        self._thread = threading.Thread(target=self._transport._read, name='universe-control', daemon=True)
        self._thread.start()

    @property
    def last_transport_error(self):
        return self._transport.last_transport_error

    def _reply(self, address, payload):
        self._transport._reply(address, payload)

    def pump(self, _event=None):
        if threading.get_ident() != self._owner:
            raise RuntimeError('control pump requires native owner thread')
        for _ in range(self._requests.maxsize):
            try:
                command, address = self._requests.get_nowait()
            except queue.Empty:
                break
            try:
                response = self.handler(command)
            except Exception as exc:
                logging.getLogger(__name__).warning('CONTROL_COMMAND_REJECTED')
                response = {'error': 'CONTROL_COMMAND_REJECTED'}
            self._reply(address, response)

    def close(self):
        if threading.get_ident() != self._owner:
            raise RuntimeError('control close requires native owner thread')
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            if self._thread.is_alive():
                raise RuntimeError('control reader did not close cleanly')
        if self._socket is not None:
            self._socket.close()
            self.path.unlink(missing_ok=True)
        self.handler = None


class RuntimeIO:
    """Attach after controller.bind, use only from NT strategy clock callbacks."""
    timer_name = 'lattice-runtime-io'

    def __init__(self, strategy, controller, sink, socket_path):
        from nautilus_trader.common import Cache
        from strategies.observability import Observability
        if type(strategy.cache) is not Cache:
            raise TypeError('original native Cache required')
        self.strategy, self.controller, self.sink = strategy, controller, sink
        self.observer = Observability(instrument_ids=strategy.instrument_ids,
            cache=strategy.cache, service=strategy.native_quote_owner,
            controller=controller, sink=sink, strategy_id=strategy.strategy_id)
        strategy.observability = self.observer
        strategy.event_sink = sink
        self._diagnostics = {}
        self.control = ControlSocket(socket_path, self._command)
        self._closed = False
        self._timer_started = False
        self._next_status_at = 0.0
        self._retirement_request_id = None
        self._retirement_next_poll = 0.0

    def start(self):
        self.sink.start()
        try:
            self.control.start()
        except BaseException:
            self.sink.stop(timeout=2)
            raise

    def start_timer(self):
        from datetime import timedelta
        # Native LiveClock queues TimeEventHandler through the node event loop;
        # never use a Python threading.Timer for Cache/native callbacks.
        self.strategy.clock.set_timer(self.timer_name, timedelta(milliseconds=100), callback=self.pump)
        self._timer_started = True

    def pump(self, event=None):
        self.control.pump(event)
        if getattr(self.controller, '_started', False):
            self.controller.progress()
        refresh = getattr(self.strategy.native_quote_owner, 'refresh_protection', None)
        if callable(refresh):
            from strategies.netting_service import PendingMarketData
            try:
                refresh()
            except PendingMarketData as exc:
                logging.getLogger(__name__).warning('PROTECTION_REFRESH_PENDING:%s', exc)
        self._poll_retirement()
        if self.sink.fail_closed:
            self.strategy.execution_enabled = False
        now = time.monotonic()
        if now < self._next_status_at:
            return
        self._next_status_at = now + 1.0
        snapshot = self.observer.compact_status()
        # Keep the existing monitor's one-page universe envelope and add resources.
        status = self.controller.runtime_universe_command({'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status'})
        from uuid import uuid4
        native = status.get('snapshot', {})
        members = {s: {'state': state, 'member_epoch': epoch, 'member_version': version}
                   for s, state, epoch, version in native.get('members', [])}
        status = dict(schema_version='HOT_UNIVERSE_V1',
            restore_status=status.get('restore_status', 'PENDING'),
            snapshot_id=uuid4().hex, page=0, page_count=1,
            universe_version=native.get('universe_version'), captured_at_ns=time.time_ns(),
            member_count=len(members), members=members,
            operations={key: {field: operation.get('receipt', {}).get(field)
                              for field in ('status', 'symbol', 'action', 'blocked_reason')}
                        for key, operation in list(getattr(self.controller, 'runtime_operations', {}).items())[-64:]},
            operation_count=len(getattr(self.controller, 'runtime_operations', {})),
            runtime_recovery={'startup': {'status': status.get('restore_status', 'PENDING')}},
            active_symbols=[s for s, row in members.items() if row['state'] == 'Active'],
            observability=snapshot, resources=self._resources())
        self.control.publish(status)
        if self.sink.fail_closed:
            self.strategy.execution_enabled = False

    @staticmethod
    def _resources():
        import resource
        import os
        result = {}
        usage = resource.getrusage(resource.RUSAGE_SELF)
        result.update(rss_peak_bytes=usage.ru_maxrss * 1024,
                      cpu_user_seconds=usage.ru_utime, cpu_system_seconds=usage.ru_stime)
        try:
            result['load_1m'] = os.getloadavg()[0]
            with open('/proc/meminfo') as stream:
                for line in stream:
                    key, value = line.split(':', 1)
                    if key in ('MemTotal', 'MemFree', 'MemAvailable'):
                        result[key + '_bytes'] = int(value.split()[0]) * 1024
            with open('/proc/self/statm') as stream:
                result['rss_bytes'] = int(stream.read(256).split()[1]) * os.sysconf('SC_PAGE_SIZE')
            disk = os.statvfs('.')
            result['disk_free_bytes'] = disk.f_bavail * disk.f_frsize
        except (OSError, ValueError, IndexError):
            result['status'] = 'PENDING'
        return result

    def _command(self, command):
        """Existing owner diagnostics, chunked only when datagram size requires it."""
        from strategies.universe_controller import validate_runtime_universe_command
        command = validate_runtime_universe_command(command)
        if command['action'] == 'stop':
            self.strategy.shutdown_system('runtime control stop')
            return {'status': 'STOP_REQUESTED'}
        if command['action'] != 'status' or 'operation_id' in command:
            return self.controller.runtime_universe_command(command)
        if 'snapshot_id' in command:
            pages = self._diagnostics.get(command['snapshot_id'])
            if pages is None or command['page'] >= len(pages):
                return {'error': 'STATUS_SNAPSHOT_UNAVAILABLE'}
            return pages[command['page']]
        if 'diagnostic' not in command:
            return json.loads(self.control._snapshot)
        import base64
        import hashlib
        from uuid import uuid4
        # Do not construct a second controller or reconstruct its lifecycle state.
        data = self.controller.runtime_universe_command(
            {'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status'})
        selector = command['diagnostic']
        if selector.startswith('operation:'):
            data = self.controller.runtime_universe_command({
                'schema_version': 'HOT_UNIVERSE_V1', 'action': 'status',
                'operation_id': selector.split(':', 1)[1]})
        elif selector not in {'stop'} and not selector.startswith('recovery:'):
            observation = self.observer._snapshot(diagnostic_symbol=selector)
            observation['instruments'] = [row for row in observation['instruments']
                if row['instrument_id'].split('-')[0].split('.')[0] == selector]
            data = {'controller': data, 'observability': observation}
        from strategies.observability import _json_value
        # Diagnostic bytes must not use the compact status collection truncation.
        raw = json.dumps(data, default=_json_value, allow_nan=False,
                         separators=(',', ':')).encode()
        identity, digest = uuid4().hex, hashlib.sha256(raw).hexdigest()
        chunks = [raw[i:i + 45000] for i in range(0, len(raw), 45000)] or [b'']
        pages = [dict(snapshot_id=identity, page=i, page_count=len(chunks),
            sha256=digest, encoding='base64', chunk=base64.b64encode(chunk).decode())
            for i, chunk in enumerate(chunks)]
        if len(self._diagnostics) >= 4:
            self._diagnostics.pop(next(iter(self._diagnostics)))
        self._diagnostics[identity] = pages
        return pages[0]

    def _poll_retirement(self):
        """One owner-thread request, native selection/lease/fence, no order ledger."""
        import time
        if self._retirement_next_poll == float('inf'):
            self.strategy.execution_enabled = False
            return
        now = time.monotonic()
        if now < self._retirement_next_poll:
            return
        self._retirement_next_poll = now + (0.1 if self._retirement_request_id is not None else 10.0)
        try:
            if self._retirement_request_id is not None:
                self.observer.poll_retirement(self._retirement_request_id)
                if self.sink.retirement_poll_state in ('ACKED', 'STALE'):
                    self._retirement_request_id = None
                return  # Never consume a completion twice or request in a loop.
            self._retirement_request_id = self.strategy.cache.request_due_terminal_retirement(
                self.strategy.clock.timestamp_ns(), buffer_secs=3600, batch_limit=16,
                timeout_ms=5000, account_lookback_secs=None)
            if self._retirement_request_id is not None:
                self._retirement_next_poll = now + 0.1
        except (RuntimeError, ValueError, TypeError, AttributeError, OSError) as exc:
            # Unknown native errors and competing leases are not permission to
            # clear pins, forget a request, or retry ambiguously consumed ACKs.
            self._retirement_next_poll = float('inf')
            self.strategy.execution_enabled = False
            logging.getLogger(__name__).error('NATIVE_RETIREMENT_FAILED type=%s', type(exc).__name__)

    def close(self):
        if threading.get_ident() != self.control._owner:
            raise RuntimeError('runtime IO close requires native owner thread')
        if self._closed:
            return
        try:
            if self._timer_started:
                self.strategy.clock.cancel_timer(self.timer_name)
        finally:
            # Join the detached reader before releasing any native-owner graph.
            self.control.close()
            try:
                if not self.sink.stop(timeout=2):
                    raise RuntimeError('bounded event sink did not close cleanly')
            finally:
                # Do not erase a replacement attachment installed by another IO.
                if self.strategy.observability is self.observer:
                    self.strategy.observability = None
                if self.strategy.event_sink is self.sink:
                    self.strategy.event_sink = None
                if getattr(self.strategy, 'runtime_io', None) is self:
                    self.strategy.runtime_io = None
                self.strategy = self.controller = self.observer = self.sink = None
                self._closed = True
