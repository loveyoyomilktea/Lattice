"""OBSERVATION_QUEUE_V1: bounded, detached, local observations.

Parent owns canonical integration and trading authority. True from enqueue means
accepted in memory, NOT persisted/backend-confirmed. Quote and explicit status
diagnostic admission are expendable; other events are critical. Never submit credentials/secrets (including inside
free text): key rejection is defense in depth, not a credential sanitizer.
Constructing a sink starts no thread and opens no file. Use exactly one sink for
the parent's existing observation path; no second trade ledger is created.
"""
import json
import math
import os
import threading
from collections import deque
from decimal import Decimal


class _LocalAppendWriter:
    """One O_APPEND write per segment-sized batch; no ambiguous-write retry.

    This provides local append semantics, not fsync/crash durability. The parent
    must guarantee exclusive writer ownership of the observation file. Rotate
    before a row would exceed the segment limit; an oversized row gets its own
    segment and is never split, but must fit the total logical-byte budget.
    Budget counts active plus every path-prefixed sibling (not unrelated files
    or filesystem block allocation). Existing over-budget history is preserved.
    Exclusive single-writer ownership and reserved .owned-quote-v1 names are
    required. Only validated quote-only closed segments in that namespace can
    be evicted, oldest first, including after restart. Legacy/unknown files,
    critical/mixed segments and active-at-start evidence are never evicted.
    Both active channels are never evicted. Class partitioning is stable within
    each worker batch (at most 128 rows); FIFO is preserved within each class,
    NOT globally across classes or lexically across active channel paths.
    The first class transition rotates; later switches reuse at most two open
    channels, avoiding an archive per alternating row. Channels are physical
    segments of this same observation stream, not independent sinks/ledgers:
    one worker, archive sequence, namespace scan and total-byte budget own all.
    Existing channel paths found on restart count toward budget and remain
    protected until rotated; no suffix relabeling makes old evidence expendable.
    Readers must enumerate path-prefixed segments, not just the primary path.
    No critical retention expiry is imposed;
    insufficient reclaimable space raises, causing the sink to fail closed.
    Hard-link archive claim plus atomic active replacement leaves no path gap;
    failure can retain a duplicate archive, never silently remove evidence.
    """
    def __init__(self, path, max_file_bytes, max_total_bytes):
        self._max_total_bytes = max_total_bytes
        self.evicted_segments = 0
        self.evicted_bytes = 0
        self._quote_only = not os.path.lexists(path)
        self._path = os.fsdecode(path)
        self._max_file_bytes = max_file_bytes
        self._archive_index = 1
        self._active_path = self._path
        self._channels = {}
        self._channel = 'primary'
        self._class = None if self._quote_only else False
        self._transitioned = False
        # Watch before scanning: timestamps alone can miss same-tick creates.
        # Unsupported platforms/watch failures retain the full-scan baseline.
        self._watch_fd = None
        try:
            import ctypes
            libc = ctypes.CDLL(None, use_errno=True)
            watch_fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
            if watch_fd >= 0:
                mask = 0x00000100 | 0x00000200 | 0x00000040 | 0x00000080 | 0x00000400 | 0x00000800
                if libc.inotify_add_watch(watch_fd, os.fsencode(os.path.dirname(self._path) or '.'), mask) >= 0:
                    self._watch_fd = watch_fd
                else:
                    os.close(watch_fd)
        except (AttributeError, OSError):
            pass
        directory, basename = os.path.split(self._path)
        prefix = basename + '.'
        with os.scandir(directory or '.') as entries:
            for entry in entries:
                if entry.name.startswith(prefix):
                    suffix = entry.name[len(prefix):]
                    suffix = suffix.split('.')[0]
                    if len(suffix) == 20 and suffix.isascii() and suffix.isdigit():
                        self._archive_index = max(self._archive_index, int(suffix) + 1)
        try:
            self._fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            self._size = os.fstat(self._fd).st_size
        except BaseException:
            if self._watch_fd is not None:
                os.close(self._watch_fd)
                self._watch_fd = None
            raise

    def _namespace_changed(self):
        if self._watch_fd is None:
            return True
        try:
            events = os.read(self._watch_fd, 65536)
        except BlockingIOError:
            return False
        # Overflow forces a rescan; a lost/moved/deleted watch fails closed.
        import struct
        offset = 0
        changed = False
        basename = os.fsencode(os.path.basename(self._path))
        while offset < len(events):
            _, mask, _, length = struct.unpack_from('iIII', events, offset)
            if mask & (0x00008000 | 0x00000400 | 0x00000800):
                raise OSError('observation directory watch lost')
            name = events[offset + 16:offset + 16 + length].split(b'\0', 1)[0]
            if mask & 0x00004000 or name == basename or name.startswith(basename + b'.'):
                changed = True
            offset += 16 + length
        return changed

    def _files(self):
        # Cache names, NOT sizes: appending to a protected sibling does not
        # change directory timestamps. Re-stat every known path before each
        # budget decision, preserving the hard limit for external appends.
        # Exclusive writer ownership is still required during the stat/write
        # interval (as with a full scan); this is not a concurrent-writer quota.
        directory, basename = os.path.split(self._path)
        directory = directory or '.'
        before = os.stat(directory)
        stamp = (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_ctime_ns)
        changed = self._namespace_changed()
        if changed or not hasattr(self, '_budget_paths'):
            with os.scandir(directory) as entries:
                paths = [os.path.join(directory, e.name) for e in entries
                         if e.name == basename or e.name.startswith(basename + '.')]
        else:
            paths = self._budget_paths
        files = [(path, os.stat(path, follow_symlinks=False).st_size) for path in paths]
        after = os.stat(directory)
        if self._watch_fd is not None:
            unstable = self._namespace_changed()
        else:
            unstable = stamp != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_ctime_ns)
        if unstable:
            # Never reuse a snapshot whose invalidation events were consumed.
            self.__dict__.pop('_budget_paths', None)
            raise OSError('observation directory changed during budget check')
        self._budget_paths = paths
        self._directory_stamp = stamp
        return files

    @staticmethod
    def _quote_segment(path):
        try:
            with open(path, 'rb') as stream:
                for line in stream:
                    if not line.endswith(b'\n'):
                        return False
                    record = json.loads(line)
                    if (record.get('contract') != 'OBSERVATION_QUEUE_V1'
                            or record.get('kind') != 'quote'):
                        return False
            return True
        except (OSError, ValueError, AttributeError):
            return False

    def _make_room(self, needed):
        files = self._files()
        total = sum(size for _, size in files)
        if total + needed <= self._max_total_bytes:
            return
        candidates = []
        for path, size in sorted(files):
            suffix = path[len(self._path) + 1:]
            parts = suffix.split('.')
            if (len(parts) == 2 and len(parts[0]) == 20 and parts[0].isascii()
                    and parts[0].isdigit() and parts[1] == 'owned-quote-v1'
                    and not os.path.islink(path) and self._quote_segment(path)):
                candidates.append((path, size))
        # Never discard evidence when even complete eviction cannot fit.
        if total + needed - sum(size for _, size in candidates) > self._max_total_bytes:
            raise OSError('observation disk budget exhausted; protected evidence retained')
        for path, size in candidates:
            os.unlink(path)
            self.evicted_segments += 1
            self.evicted_bytes += size
            total -= size
            if total + needed <= self._max_total_bytes:
                return

    def _select_class(self, quote):
        """Two lazy physical channels, still one writer and budget owner.

        Rotate the first transition for compatibility with chronological runs.
        On subsequent alternation reuse a channel, not a row-sized archive.
        Active-at-start channels are always protected, regardless of contents.
        """
        if self._class is None or self._class == quote:
            self._class = quote
            return
        if not self._transitioned:
            if self._size:
                self._rotate()
            self._class = quote
            self._transitioned = True
            return
        current = (self._fd, self._size, self._quote_only, self._class, self._active_path)
        key = 'quote' if quote else 'protected'
        # The original path remains the channel of its most recent class.
        for name, state in self._channels.items():
            if state[3] == quote:
                key = name
                break
        if key not in self._channels:
            active = self._path + '.channel-' + key + '-v1'
            existed = os.path.lexists(active)
            fd = os.open(active, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                self._channels[key] = (fd, os.fstat(fd).st_size, not existed, quote, active)
            except BaseException:
                os.close(fd)
                raise
        self._channels[self._channel] = current
        self._channel = key
        self._fd, self._size, self._quote_only, self._class, self._active_path = self._channels.pop(key)
        # Unknown/preexisting bytes must not be mixed with new quote records.
        if quote and self._size and not self._quote_only:
            self._rotate()

    def _rotate(self):
        import tempfile
        directory = os.path.dirname(self._path) or '.'
        fd, temporary = tempfile.mkstemp(prefix='.observation-rotate-', dir=directory)
        try:
            while True:
                tag = 'owned-quote-v1' if self._quote_only else 'protected-v1'
                archive = f'{self._path}.{self._archive_index:020d}.{tag}'
                self._archive_index += 1
                try:
                    os.link(self._active_path, archive)
                except FileExistsError:
                    continue
                break
            # Atomic active pathname replacement: never unlink/recreate a gap.
            os.replace(temporary, self._active_path)
            old_fd, self._fd = self._fd, fd
            fd = None
            os.close(old_fd)
            self._size = 0
            self._quote_only = True
        finally:
            if fd is not None:
                os.close(fd)
            if os.path.exists(temporary):
                os.unlink(temporary)

    def append(self, line):
        self.append_batch([line])

    def append_batch(self, lines):
        # Stable class partition retains FIFO within each physical channel.
        # Cross-class file order is deliberately not a global event chronology.
        order = list(range(len(lines)))
        if lines:
            first = json.loads(lines[0]).get('kind') == 'quote'
            order.sort(key=lambda i: (json.loads(lines[i]).get('kind') == 'quote') != first)
        self._batch_completed_indices = []
        self._batch_failed_indices = []
        try:
            self._append_ordered_batch([lines[i] for i in order])
        except BaseException:
            self._batch_completed_indices = order[:self._batch_written]
            self._batch_failed_indices = order[self._batch_written:self._batch_written + self._batch_failed]
            raise

    def _append_ordered_batch(self, lines):
        """Reserve once, then write whole-row runs fitting each segment.

        Progress describes confirmed rows and ambiguous rows on failure; never
        retry a short write. Under budget pressure retain the old row-at-a-time
        eviction/progress semantics (a whole batch need not fit simultaneously).
        """
        self._batch_written = 0
        self._batch_failed = 0
        if not lines:
            return
        try:
            self._make_room(sum(map(len, lines)))
        except OSError as exc:
            if len(lines) == 1 or str(exc) != 'observation disk budget exhausted; protected evidence retained':
                self._batch_failed = 1
                raise
            # Normal throughput never takes this path. It allows rolling quote
            # retention and preserves a writable critical prefix at quota.
            completed = 0
            for line in lines:
                try:
                    self._append_ordered_batch([line])
                except BaseException:
                    self._batch_written += completed
                    raise
                completed += 1
            self._batch_written = completed
            return
        offset = 0
        while offset < len(lines):
            self._batch_failed = 1
            quote = json.loads(lines[offset]).get('kind') == 'quote'
            self._select_class(quote)
            if self._size and self._size + len(lines[offset]) > self._max_file_bytes:
                self._rotate()
            end = offset
            size = self._size
            while end < len(lines):
                if (json.loads(lines[end]).get('kind') == 'quote') != quote:
                    break
                length = len(lines[end])
                if size and size + length > self._max_file_bytes:
                    break
                size += length
                end += 1
            chunk = lines[offset:end]
            # Mark before writing: ambiguous/partial critical writes stay protected.
            if any(json.loads(line).get('kind') != 'quote' for line in chunk):
                self._quote_only = False
            data = b''.join(chunk)
            self._batch_failed = len(chunk)
            if os.write(self._fd, data) != len(data):
                raise OSError('observation append incomplete')
            self._size += len(data)
            self._batch_written += len(chunk)
            self._batch_failed = 0
            offset = end

    def close(self):
        channels, self._channels = self._channels, {}
        for fd, *_ in channels.values():
            os.close(fd)
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)
        watch_fd, self._watch_fd = self._watch_fd, None
        if watch_fd is not None:
            os.close(watch_fd)


class _CappedSegmentsWriter:
    """Explicit one-channel retention, unrelated to legacy class retention.

    max_files counts data segments INCLUDING active (manifest is metadata only).
    A fresh, exclusive path namespace is required for every session. No restart
    adoption or concurrent external namespace mutation is supported. No fsync
    durability is promised. CAP_STOP never deletes; ROLLING_RECENT deliberately
    expires even critical evidence, but only unreferenced sealed segments created
    here. Current active/open segments and foreign namespaces never qualify.
    """
    def __init__(self, path, max_file_bytes, max_files, policy):
        if policy not in ('CAP_STOP', 'ROLLING_RECENT'):
            raise ValueError('explicit capped policy required')
        if type(max_file_bytes) is not int or max_file_bytes <= 0:
            raise ValueError('max_file_bytes must be positive')
        if type(max_files) is not int or max_files <= 0:
            raise ValueError('max_files must be positive')
        self._path = os.fsdecode(path)
        self._max_file_bytes = max_file_bytes
        self._max_files = max_files
        self.policy = policy
        self._segments = []
        self._fd = None
        self._index = 0
        self._size = 0
        self._reason = None
        self.evicted_segments = self.evicted_bytes = 0
        self.lifetime_bytes = 0
        self._batch_written = self._batch_failed = 0
        self._batch_completed_indices = []
        self._batch_failed_indices = []
        self._identities = {}
        self._references = {}
        self._manifest_fd = None
        self.manifest_path = self._path + '.manifest.json'
        directory, basename = os.path.split(self._path)
        with os.scandir(directory or '.') as entries:
            if any(e.name == basename or e.name.startswith(basename + '.') for e in entries):
                raise OSError('capped namespace must be fresh')
        import uuid
        self._session = uuid.uuid4().hex
        try:
            self._manifest_fd = os.open(self.manifest_path,
                                       os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            stat = os.fstat(self._manifest_fd)
            self._identities[self.manifest_path] = (stat.st_dev, stat.st_ino)
            self._new_segment()
            self._save_manifest()
        except BaseException:
            self.close()
            raise

    def _verify_namespace(self):
        import stat
        directory, basename = os.path.split(self._path)
        with os.scandir(directory or '.') as entries:
            names = {e.name for e in entries
                     if e.name == basename or e.name.startswith(basename + '.')}
        if names != {os.path.basename(p) for p in self._identities}:
            raise OSError('capped namespace changed')
        for path, identity in self._identities.items():
            info = os.stat(path, follow_symlinks=False)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or (info.st_dev, info.st_ino) != identity):
                raise OSError('capped ownership changed')
        for path, size in self._segments:
            if os.stat(path, follow_symlinks=False).st_size != size:
                raise OSError('capped segment size changed')

    def _save_manifest(self):
        # Ownership metadata only: never duplicate event payloads here.
        data = json.dumps({'contract': 'CAPPED_SEGMENTS_V1', 'session': self._session,
                           'policy': self.policy, 'max_files': self._max_files,
                           'max_file_bytes': self._max_file_bytes,
                           'segments': [{'name': os.path.basename(p),
                                         'device': self._identities[p][0],
                                         'inode': self._identities[p][1],
                                         'sealed': p != self._segments[-1][0]}
                                        for p, _ in self._segments]}).encode()
        os.lseek(self._manifest_fd, 0, os.SEEK_SET)
        if os.write(self._manifest_fd, data) != len(data):
            raise OSError('manifest write incomplete')
        os.ftruncate(self._manifest_fd, len(data))

    @property
    def segment_paths(self):
        return [segment[0] for segment in self._segments]

    def _new_segment(self):
        name = self._path if self._index == 0 else f'{self._path}.{self._index:020d}.capped-v1'
        self._fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        info = os.fstat(self._fd)
        self._identities[name] = (info.st_dev, info.st_ino)
        self._segments.append((name, 0))
        self._size = 0
        self._index += 1

    def append(self, line):
        self.append_batch([line])

    def append_batch(self, lines):
        self._batch_written = self._batch_failed = 0
        self._batch_completed_indices = []
        self._batch_failed_indices = []
        for index, line in enumerate(lines):
            self._batch_failed = 1
            self._batch_failed_indices = [index]
            try:
                if self._reason == 'NO_DELETABLE_SEGMENTS':
                    self._reason = None
                if self._reason:
                    raise OSError('capped stream locked')
                if len(line) > self._max_file_bytes:
                    raise OSError('row exceeds file cap')
                self._verify_namespace()
                if self._size + len(line) > self._max_file_bytes:
                    if len(self._segments) == self._max_files:
                        if self.policy == 'CAP_STOP':
                            raise OSError('segment cap exhausted')
                        # Only sealed, unreferenced own-session segments qualify.
                        # The active descriptor is never closed to make it eligible.
                        pinned = {r.get('segment_path') for r in self._references.values()}
                        candidate = next(((p, n) for p, n in self._segments[:-1]
                                          if p not in pinned), None)
                        # Legacy optional one-file mode has no sealed sibling.
                        # Seal the unreferenced file first; never unlink an open
                        # active file, and never close it if it is referenced.
                        if (candidate is None and self._max_files == 1
                                and self._segments[0][0] not in pinned):
                            os.close(self._fd)
                            self._fd = None
                            candidate = self._segments[0]
                        if candidate is None:
                            raise OSError('NO_DELETABLE_SEGMENTS')
                        oldest, size = candidate
                        self._verify_namespace()
                        os.unlink(oldest)
                        self._segments.remove(candidate)
                        self._identities.pop(oldest)
                        self.evicted_segments += 1
                        self.evicted_bytes += size
                    if self._fd is not None:
                        os.close(self._fd)
                        self._fd = None
                    self._new_segment()
                    self._save_manifest()
                reference = getattr(self, '_current_reference', None)
                if reference is not None:
                    reference.update(segment_path=self._segments[-1][0],
                                     segment_identity=self._identities[self._segments[-1][0]],
                                     offset=self._size, length=len(line), state='writing')
                written = os.write(self._fd, line)
                self._size += written
                self.lifetime_bytes += written
                self._segments[-1] = (self._segments[-1][0], self._size)
                if written != len(line):
                    raise OSError('observation append incomplete')
                if reference is not None:
                    reference['state'] = 'written'
            except BaseException as exc:
                if self._reason is None:
                    self._reason = ('cap_exhausted' if str(exc) == 'segment cap exhausted'
                                    else 'oversized_row' if str(exc) == 'row exceeds file cap'
                                    else 'NO_DELETABLE_SEGMENTS' if str(exc) == 'NO_DELETABLE_SEGMENTS'
                                    else 'write_failed')
                raise
            self._batch_written += 1
            self._batch_completed_indices.append(index)
            self._batch_failed = 0
            self._batch_failed_indices = []

    def close(self):
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)
        fd, self._manifest_fd = self._manifest_fd, None
        if fd is not None:
            os.close(fd)


def _detach_observation(value):
    """Copy JSON containers and freeze domain leaves using default=str semantics.

    No caller-owned mutable value reaches the worker. Validate keys on this same
    traversal, before JSON encoding, rather than round-tripping through JSON.
    Decimal nonfinite values are rejected, not hidden inside string fallback.
    Cycles/excessive depth fail admission via the sanitized RecursionError path.
    """
    if isinstance(value, dict):
        detached = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError('observation keys must be strings')
            normalized = key.lower().replace('_', '').replace('-', '')
            if any(word in normalized for word in
                   ('secret', 'password', 'credential', 'authorization', 'privatekey',
                    'apikey', 'accesstoken', 'refreshtoken')):
                raise ValueError('credentials forbidden in observations')
            detached[key] = _detach_observation(item)
        return detached
    if isinstance(value, (list, tuple)):
        return [_detach_observation(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('nonfinite observation')
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValueError('nonfinite observation')
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    # Match the parent's former json.dumps(default=str) for domain objects;
    # conversion happens synchronously, never after caller mutation.
    try:
        return str(value)
    except Exception:
        raise ValueError('invalid observation value') from None


_DEFAULT_FILE_BYTES = object()


class BoundedEventSink:
    """Single-use sink. writer, if supplied, transfers exclusive ownership.

    writer.append(bytes) must finish the whole row or raise. Optional
    append_batch(list[bytes]) has the same all-or-raise batch contract;
    exceptions leave submitted rows ambiguous unless the local writer reports
    explicit progress. writer.close() is
    called once. It runs only on the worker, except close on stop-before-start.
    A blocked writer cannot be killed safely: stop returns False on deadline,
    latches failure, and a later stop can join after the writer is released.
    worker_error exposes the original exception to trusted parent code; never
    log its message/traceback blindly. snapshot contains safe types/counts only.
    The local writer rotates at max_file_bytes (16 MiB), retaining critical
    archives within max_total_bytes (64 MiB); only owned quote archives expire.
    A supplied writer owns its own persistence/rotation/budget policy.

    segment_policy=None preserves the legacy writer. Explicit CAP_STOP or
    ROLLING_RECENT selects a single FIFO physical channel, disables pending
    quote replacement, and defaults to 512 MiB per data file / three data files
    including active. max_total_bytes is then derived from those two limits;
    its legacy argument does not impose a second budget. CAP_STOP latches on
    the first row needing a fourth segment; ROLLING_RECENT explicitly permits
    deletion of the oldest UNREFERENCED sealed this-session segment, including
    critical. Referenced oldest segments are skipped. If none qualify, writing
    pauses with NO_DELETABLE_SEGMENTS and fail_closed is true until a release
    allows progress; no flatten/trading action is emitted. stop preserves the
    unwritten queue suffix rather than claiming persistence.
    Use a fresh exclusive namespace per session; the metadata manifest is not
    an observation ledger or restart authorization. Readers enumerate the
    manifest's ordered segments, not just the original active pathname.
    """
    def __init__(self, path, *, capacity, writer=None, max_event_bytes=65536,
                 max_file_bytes=_DEFAULT_FILE_BYTES, max_total_bytes=64 * 1024 * 1024,
                 segment_policy=None, max_files=None, max_active_references=None):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError('capacity must be an explicit positive integer')
        if type(max_event_bytes) is not int or max_event_bytes <= 0:
            raise ValueError('max_event_bytes must be a positive integer')
        if max_file_bytes is _DEFAULT_FILE_BYTES:
            max_file_bytes = (512 if segment_policy is not None else 16) * 1024 * 1024
        if type(max_file_bytes) is not int or max_file_bytes <= 0:
            raise ValueError('max_file_bytes must be a positive integer')
        if type(max_total_bytes) is not int or max_total_bytes <= 0:
            raise ValueError('max_total_bytes must be a positive integer')
        if segment_policy is not None and segment_policy not in ('CAP_STOP', 'ROLLING_RECENT'):
            raise ValueError('explicit capped policy required')
        if segment_policy is None and max_files is not None:
            raise ValueError('max_files requires explicit segment_policy')
        if segment_policy is not None:
            if writer is not None:
                raise ValueError('capped policy cannot use custom writer')
            if max_files is None:
                max_files = 3
            if type(max_files) is not int or max_files <= 0:
                raise ValueError('max_files must be positive')
            max_total_bytes = max_files * max_file_bytes
            max_event_bytes = min(max_event_bytes, max_file_bytes)
        if max_active_references is None:
            max_active_references = capacity
        if type(max_active_references) is not int or max_active_references <= 0:
            raise ValueError('max_active_references must be positive')
        self._reference_lock = threading.RLock()
        self._references = {}
        self._record_references = {}
        self._max_active_references = max_active_references
        self._segment_policy = segment_policy
        self._max_files = max_files
        self._max_total_bytes = max_total_bytes
        self._path = os.fspath(path)
        self._writer = writer
        self._capacity = capacity
        self._max_event_bytes = max_event_bytes
        self._max_file_bytes = max_file_bytes
        self._condition = threading.Condition()
        self._queue = deque()
        self._quote_pending = {}
        self._thread = None
        self._stopping = False
        self._fail_closed = False
        self._worker_error = None
        self._close_error = None
        self._closed = False
        self._critical_rejected = 0
        self._diagnostic_rejected = 0
        self._invalid_rejected = 0
        self._coalesced = 0
        self._written = 0
        self._write_failed = 0
        self._accepted = 0
        self._inflight = False
        self._inflight_count = 0
        self._write_paused = False

    @property
    def fail_closed(self):
        with self._condition:
            return self._fail_closed or self._write_paused

    @property
    def worker_error(self):
        with self._condition:
            return self._worker_error

    def start(self):
        """Explicitly start the one worker; duplicate/restart is an error."""
        with self._condition:
            if self._thread is not None or self._stopping:
                raise RuntimeError('observation sink is single-use')
            self._thread = threading.Thread(target=self._run, name='observation-jsonl', daemon=True)
            try:
                self._thread.start()
            except BaseException as exc:
                self._worker_error = exc
                self._fail_closed = True
                self._stopping = True
                self._thread = None
                raise

    def enqueue_diagnostic(self, kind, payload, *, symbol=None):
        """Admit expendable status through the same bounded queue and writer.

        Only status is diagnostic: callers cannot downgrade accepted/fill or
        reference evidence. Pending status replaces its own kind/symbol slot,
        including under capped retention; admission never latches failure.
        True acknowledges memory admission, not persistence.
        """
        if kind != 'status':
            raise ValueError('only status is an expendable diagnostic')
        return self._enqueue(kind, payload, symbol=symbol, diagnostic=True)

    def enqueue(self, kind, payload, *, symbol=None):
        return self._enqueue(kind, payload, symbol=symbol)

    def _enqueue(self, kind, payload, *, symbol=None, diagnostic=False):
        """Detach and enqueue without waiting for capacity or doing file I/O.

        False always means rejected; parent must revoke new risk when
        fail_closed is latched, including asynchronous failures seen by polling.
        Invalid input raises sanitized ValueError; critical input also latches.
        Caller must bound callback payload size and never include secrets.
        """
        try:
            if not isinstance(kind, str) or not kind or not isinstance(payload, dict):
                raise ValueError
            if symbol is not None and (not isinstance(symbol, str) or not symbol):
                raise ValueError
            record = {'contract': 'OBSERVATION_QUEUE_V1', 'kind': kind,
                      'symbol': symbol, 'payload': _detach_observation(payload),
                      'coalesced_count': 0}
            if diagnostic:
                record['diagnostic'] = True
            raw = json.dumps(record, allow_nan=False).encode()
            if len(raw) + 1 > self._max_event_bytes:
                raise ValueError
        except (ValueError, TypeError, OverflowError, RecursionError):
            with self._condition:
                self._invalid_rejected += 1
                if kind != 'quote' and not diagnostic:
                    self._fail_closed = True
            raise ValueError('observation rejected: invalid, forbidden or oversized data') from None
        with self._condition:
            if self._thread is None or self._stopping or self._worker_error is not None:
                return self._reject(kind, diagnostic=diagnostic)
            key = (('diagnostic', kind, symbol) if diagnostic else
                   symbol if kind == 'quote' and symbol is not None and self._segment_policy is None else None)
            if key is not None:
                pending = self._quote_pending.get(key)
                if pending is not None:
                    previous = pending[0]
                    record['coalesced_count'] = previous['coalesced_count'] + 1
                    raw = json.dumps(record, allow_nan=False).encode()
                    if len(raw) + 1 > self._max_event_bytes:
                        self._invalid_rejected += 1
                        raise ValueError('observation rejected: invalid, forbidden or oversized data')
                    pending[:] = [record, raw + b'\n']
                    self._coalesced += 1
                    self._accepted += 1
                    return True
            if len(self._queue) >= self._capacity:
                return self._reject(kind, diagnostic=diagnostic)
            pending = [record, raw + b'\n']
            self._queue.append(pending)
            if key is not None:
                self._quote_pending[key] = pending
            self._accepted += 1
            self._condition.notify()
            return True

    def enqueue_pinned(self, kind, payload, reference_id, symbol=None):
        """Canonical pre-submit API: return a pinned row token or None.

        reference_id is the native order/admission identity, NOT a decision ID
        assumed globally unique. Reusing an identity creates independent tokens.
        Include the actually consumed inputs in this one event before submit.
        No later pin-by-ID exists: it could refer to evidence already evicted.
        """
        identity = reference_id if isinstance(reference_id, tuple) else (reference_id,)
        return self.enqueue_referenced(kind, payload, reference_identity=identity, symbol=symbol)

    def release_reference(self, token, *, terminal, late_event_fence):
        """Canonical order release; requires native terminal and late fence."""
        self.unpin_reference(token, terminal=terminal, late_event_fence=late_event_fence)

    def release_desired_reference(self, token, *, native_slots, symbol, side, level):
        """Release only when native state proves this desired generation retired.

        Native ``desired_reference_view`` is the sole retirement authority; its
        returned tuple is compared to the pinned identity without accepting
        caller-supplied terminal/fence flags or proof-shaped booleans. Queued
        evidence stays pinned until the worker confirms its append succeeded.
        """
        view_reader = getattr(native_slots, 'desired_reference_view', None)
        if not callable(view_reader):
            return False
        native_view = view_reader(symbol, side, level)
        if (not isinstance(native_view, tuple) or len(native_view) != 3
                or type(native_view[0]) is not int or native_view[0] < 0):
            return False
        current_generation, price_ticks, quantity_atoms = native_view
        if ((price_ticks is None) != (quantity_atoms is None)
                or (price_ticks is not None and type(price_ticks) is not int)
                or (quantity_atoms is not None and type(quantity_atoms) is not int)
                or (quantity_atoms is not None and quantity_atoms < 0)):
            return False
        with self._condition:
            with self._reference_lock:
                reference = self._references[token]
                identity = reference['reference_identity']
                if (len(identity) != 5 or identity[0] != 'desired'
                        or (symbol, side, level) != identity[1:4]
                        or type(identity[3]) is not int or type(identity[4]) is not int):
                    return False
                if current_generation <= identity[4]:
                    return False
                if reference['state'] == 'pending':
                    reference['release_after_write'] = True
                    return True
                if reference['state'] != 'written':
                    return False
                del self._references[token]
            self._condition.notify_all()
            return True

    def enqueue_referenced(self, kind, payload, *, reference_identity, symbol=None):
        """Atomically enqueue AND pin this exact row before the worker can see it.

        Returns an opaque token, or None on rejection. Only explicit capped
        writers support this protocol. Identity is a native caller-owned tuple
        of nonempty strings/integers, not a copied decision/admission ledger.
        A token acknowledges memory acceptance, NEVER persistence or fsync.
        Hold it until native terminal AND late-event fence have both completed.
        The number of live tokens is bounded independently of queue occupancy.
        """
        if self._segment_policy is None:
            raise ValueError('reference pins require explicit capped policy')
        if (not isinstance(reference_identity, tuple) or not reference_identity
                or len(reference_identity) > 8
                or any(type(x) not in (str, int) or
                       (isinstance(x, str) and (not x or len(x) > 256)) or
                       (type(x) is int and x.bit_length() > 128)
                       for x in reference_identity)):
            raise ValueError('bounded native reference identity required')
        with self._condition:
            with self._reference_lock:
                if len(self._references) >= self._max_active_references:
                    self._reject(kind)
                    return None
            if not self.enqueue(kind, payload, symbol=symbol):
                return None
            record = self._queue[-1][0]
            import uuid
            token = uuid.uuid4().hex
            with self._reference_lock:
                self._references[token] = dict(reference_identity=reference_identity,
                                               state='pending', segment_path=None,
                                               segment_identity=None, offset=None, length=None)
                self._record_references[id(record)] = token
            return token

    @property
    def retirement_poll_state(self):
        """Last native poll outcome; no receipt or order identities retained."""
        return getattr(self, '_retirement_poll_state', 'PENDING')

    def release_native_retirement(self, native_cache, request_id):
        """Poll the actual Cache durable close ACK; never accept caller receipts.

        Cache validates dependency closure and installs its native tombstone/fence
        before returning retired order versions. Missing APIs, pending, STALE and
        exceptions retain every pin. Only this existing reference index is scanned;
        no Python order ledger or token mirror is constructed. An ACK may precede
        the writer: that reference remains protected until append succeeds.
        """
        self._retirement_poll_state = 'PENDING'
        reader = getattr(native_cache, 'poll_terminal_retirement', None)
        if not callable(reader):
            return False
        receipt = reader(request_id)
        if isinstance(receipt, dict) and receipt.get('request_id') == request_id:
            self._retirement_poll_state = 'STALE' if receipt.get('status') == 'STALE' else 'PENDING'
        if (not isinstance(receipt, dict) or receipt.get('request_id') != request_id
                or receipt.get('status') == 'STALE'
                or not receipt.get('owner_id') or not receipt.get('lease_id')
                or type(receipt.get('reset_generation')) is not int):
            return False
        orders = receipt.get('orders')
        if not isinstance(orders, (list, tuple)):
            return False
        retired = set()
        for row in orders:
            if (not isinstance(row, (list, tuple)) or len(row) != 3
                    or type(row[1]) is not int or row[1] < 1 or not row[2]):
                return False
            retired.add((str(row[0]),))
        with self._condition:
            with self._reference_lock:
                for token, reference in list(self._references.items()):
                    if reference['reference_identity'] not in retired:
                        continue
                    if reference['state'] == 'written':
                        del self._references[token]
                    elif reference['state'] == 'pending':
                        reference['release_after_write'] = True
            self._condition.notify_all()
        self._retirement_poll_state = 'ACKED'
        return True

    def reference_tokens(self, reference_id):
        """Resolve existing native order identity without a second order index."""
        identity = reference_id if isinstance(reference_id, tuple) else (reference_id,)
        with self._reference_lock:
            return tuple(token for token, row in self._references.items()
                         if row['reference_identity'] == identity)

    def reference_status(self, token):
        """Read a live token's exact row location; 'written' is not fsync durable.

        Unknown/released/foreign tokens raise KeyError, never silently repin a
        segment which may already have expired. Failed writes stay protected.
        """
        with self._reference_lock:
            return dict(self._references[token])

    def unpin_reference(self, token, *, terminal, late_event_fence):
        """Release only after BOTH native terminal and late-event fence attestations.

        These explicit booleans are caller attestations, not sink verification
        of trading state. Pending/in-flight release is prohibited even with both
        attestations, so queued evidence can never lose protection accidentally.
        This changes retention eligibility only; it never issues trading actions.
        """
        if terminal is not True or late_event_fence is not True:
            raise ValueError('terminal and late-event fence are both required')
        with self._condition:
            with self._reference_lock:
                reference = self._references[token]
                if reference['state'] != 'written':
                    raise ValueError('reference record is not confirmed written')
                del self._references[token]
            self._condition.notify_all()

    def _append_capped_batch(self, batch):
        # Atomic location binding and eviction share the reference lock. Pause
        # releases it so terminal/fence acknowledgements can make room.
        writer = self._writer
        completed = []
        for index, (record, line) in enumerate(batch):
            with self._reference_lock:
                token = self._record_references.get(id(record))
            while True:
                try:
                    with self._reference_lock:
                        reference = self._references.get(token)
                        writer._current_reference = reference
                        try:
                            writer.append(line)
                        finally:
                            writer._current_reference = None
                except BaseException as exc:
                    if str(exc) == 'NO_DELETABLE_SEGMENTS':
                        with self._condition:
                            self._write_paused = True
                            if not self._stopping:
                                self._condition.wait(timeout=.05)
                                continue
                        # Graceful stop preserves the unattempted FIFO suffix.
                        writer._batch_written = len(completed)
                        writer._batch_failed = 0
                        writer._batch_completed_indices = completed
                        writer._batch_failed_indices = []
                        raise
                    with self._reference_lock:
                        self._record_references.pop(id(record), None)
                        if reference is not None:
                            reference['state'] = 'failed'
                    writer._batch_written = len(completed)
                    writer._batch_failed = 1
                    writer._batch_completed_indices = completed
                    writer._batch_failed_indices = [index]
                    raise
                break
            with self._reference_lock:
                self._record_references.pop(id(record), None)
                if token is not None:
                    reference = self._references.get(token)
                    if (reference is not None and reference.get('release_after_write')
                            and reference.get('state') == 'written'):
                        del self._references[token]
            with self._condition:
                self._write_paused = False
            completed.append(index)
            # Progress must be visible while a later row waits for a pin fence.
            with self._condition:
                self._written += 1
        writer._batch_written = len(completed)
        writer._batch_completed_indices = completed

    def _reject(self, kind, *, diagnostic=False):
        if kind == 'quote' or diagnostic:
            self._diagnostic_rejected += 1
        else:
            self._critical_rejected += 1
            self._fail_closed = True
        return False

    def snapshot(self):
        """Safe status for parent polling; no payload, path or exception text."""
        with self._condition:
            return {'contract': 'OBSERVATION_QUEUE_V1', 'capacity': self._capacity,
                    'segment_policy': self._segment_policy, 'max_files': self._max_files,
                    'max_active_references': self._max_active_references,
                    'max_file_bytes': self._max_file_bytes,
                    'disk_files': len(getattr(self._writer, '_segments', [])),
                    'disk_bytes': sum(size for _, size in getattr(self._writer, '_segments', [])),
                    'disk_lifetime_bytes': getattr(self._writer, 'lifetime_bytes', 0),
                    'disk_reason': getattr(self._writer, '_reason', None),
                    'write_paused': self._write_paused,
                    'pending': len(self._queue), 'inflight': self._inflight,
                    'inflight_count': self._inflight_count,
                    'max_total_bytes': self._max_total_bytes,
                    'disk_evicted_segments': getattr(self._writer, 'evicted_segments', 0),
                    'disk_evicted_bytes': getattr(self._writer, 'evicted_bytes', 0),
                    'accepted': self._accepted, 'written': self._written,
                    'coalesced': self._coalesced, 'critical_rejected': self._critical_rejected,
                    'diagnostic_rejected': self._diagnostic_rejected,
                    'invalid_rejected': self._invalid_rejected, 'write_failed': self._write_failed,
                    'fail_closed': self._fail_closed or self._write_paused, 'stopping': self._stopping,
                    'closed': self._closed,
                    'worker_alive': self._thread is not None and self._thread.is_alive(),
                    'worker_error_type': type(self._worker_error).__name__ if self._worker_error else None,
                    'close_error_type': type(self._close_error).__name__ if self._close_error else None}

    def _run(self):
        try:
            if self._writer is None:
                if self._segment_policy is None:
                    self._writer = _LocalAppendWriter(self._path, self._max_file_bytes, self._max_total_bytes)
                else:
                    self._writer = _CappedSegmentsWriter(self._path, self._max_file_bytes,
                                                         self._max_files, self._segment_policy)
                    self._writer._references = self._references
            while True:
                with self._condition:
                    self._condition.wait_for(lambda: self._queue or self._stopping)
                    if not self._queue:
                        return
                    append_batch = getattr(self._writer, 'append_batch', None)
                    count = min(128 if callable(append_batch) else 1, len(self._queue))
                    batch = [self._queue.popleft() for _ in range(count)]
                    for record, _ in batch:
                        if record.get('diagnostic'):
                            self._quote_pending.pop(('diagnostic', record['kind'], record['symbol']), None)
                        elif record['kind'] == 'quote' and record['symbol'] is not None:
                            self._quote_pending.pop(record['symbol'], None)
                    self._inflight = True
                    self._inflight_count = count
                try:
                    if isinstance(self._writer, _CappedSegmentsWriter):
                        self._append_capped_batch(batch)
                    elif callable(append_batch):
                        append_batch([line for _, line in batch])
                    else:
                        self._writer.append(batch[0][1])
                except BaseException as exc:
                    with self._condition:
                        paused_stop = (isinstance(self._writer, _CappedSegmentsWriter)
                                       and self._writer._reason == 'NO_DELETABLE_SEGMENTS'
                                       and self._stopping)
                        if not paused_stop:
                            self._worker_error = exc
                        if isinstance(self._writer, (_LocalAppendWriter, _CappedSegmentsWriter)):
                            written = self._writer._batch_written
                            failed = self._writer._batch_failed
                        else:
                            # Custom batch writers have no partial-progress
                            # contract: all submitted rows are ambiguous.
                            written, failed = 0, count
                        if not isinstance(self._writer, _CappedSegmentsWriter):
                            self._written += written
                        self._write_failed += failed
                        # Unattempted rows remain inspectable in FIFO order.
                        # Restore a quote index only if no newer pending quote
                        # with the same symbol arrived during the write.
                        if isinstance(self._writer, (_LocalAppendWriter, _CappedSegmentsWriter)):
                            attempted = set(self._writer._batch_completed_indices + self._writer._batch_failed_indices)
                            remaining = [pending for i, pending in enumerate(batch) if i not in attempted]
                        else:
                            remaining = batch[written + failed:]
                        for pending in reversed(remaining):
                            self._queue.appendleft(pending)
                            record = pending[0]
                            if record.get('diagnostic'):
                                self._quote_pending.setdefault(('diagnostic', record['kind'], record['symbol']), pending)
                            elif record['kind'] == 'quote' and record['symbol'] is not None:
                                self._quote_pending.setdefault(record['symbol'], pending)
                        if not paused_stop:
                            self._fail_closed = True
                        self._inflight = False
                        self._inflight_count = 0
                    if paused_stop:
                        return
                    raise
                else:
                    with self._condition:
                        if not isinstance(self._writer, _CappedSegmentsWriter):
                            self._written += count
                        self._inflight = False
                        self._inflight_count = 0
        except BaseException as exc:
            with self._condition:
                self._worker_error = exc
                self._fail_closed = True
        finally:
            self._close_once()

    def _close_once(self):
        with self._condition:
            if self._closed:
                return
            self._closed = True
        if self._writer is not None:
            try:
                self._writer.close()
            except BaseException as exc:
                with self._condition:
                    self._close_error = exc
                    if self._worker_error is None:
                        self._worker_error = exc
                    self._fail_closed = True

    def stop(self, *, timeout):
        """Stop admission, drain and join within timeout; True means joined only.

        Always inspect worker_error/fail_closed and pending/written counts;
        a joined worker can have failed. Timeout never closes an in-use writer.
        """
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0:
            raise ValueError('timeout must be finite and nonnegative')
        with self._condition:
            self._stopping = True
            self._condition.notify_all()
            thread = self._thread
        if thread is None:
            self._close_once()
            return True
        thread.join(timeout)
        alive = thread.is_alive()
        if alive:
            with self._condition:
                self._fail_closed = True
        return not alive
