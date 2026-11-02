"""Batched real-file writes preserve quotas, FIFO and failure accounting."""
import json
import threading
from unittest import mock

import pytest

from runtime_support import bounded_event_sink as module


def row(i=0, kind='fill'):
    return (json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': kind,
                        'payload': {'id': i}}) + '\n').encode()


def test_batch_reserves_once_and_writes_once(tmp_path):
    writer = module._LocalAppendWriter(tmp_path / 'events', 100000, 100000)
    lines = [row(i) for i in range(128)]
    try:
        with mock.patch.object(writer, '_make_room', wraps=writer._make_room) as room, \
                mock.patch.object(module.os, 'write', wraps=module.os.write) as write:
            writer.append_batch(lines)
        assert room.call_args_list == [mock.call(sum(map(len, lines)))]
        assert write.call_count == 1
        assert (tmp_path / 'events').read_bytes() == b''.join(lines)
    finally:
        writer.close()


def test_batch_rotation_exact_rows_and_protected_tags(tmp_path):
    path = tmp_path / 'events'
    lines = [row(i, 'quote' if i < 2 else 'fill') for i in range(6)]
    limit = len(lines[0]) + len(lines[1])
    writer = module._LocalAppendWriter(path, limit, 100000)
    try:
        writer.append_batch(lines)
    finally:
        writer.close()
    segments = sorted(tmp_path.glob('events.*')) + [path]
    assert b''.join(p.read_bytes() for p in segments) == b''.join(lines)
    assert all(p.stat().st_size <= limit for p in segments)
    assert segments[0].name.endswith('owned-quote-v1')
    assert all(p.name.endswith('protected-v1') for p in segments[1:-1])


class GateWriter:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.batches = []

    def append_batch(self, lines):
        self.batches.append(list(lines))
        if len(self.batches) == 1:
            self.entered.set()
            assert self.release.wait(2)

    def append(self, line):
        raise AssertionError('worker did not batch')

    def close(self):
        pass


def test_worker_bounded_batches_fifo_quote_index_and_accounting(tmp_path):
    writer = GateWriter()
    sink = module.BoundedEventSink(tmp_path / 'events', capacity=300, writer=writer)
    sink.start()
    try:
        assert sink.enqueue('fill', {'id': -1})
        assert writer.entered.wait(1)
        with sink._condition:
            for i in range(260):
                assert sink.enqueue('fill', {'id': i})
            assert sink.enqueue('quote', {'id': 1}, symbol='BTC')
            assert sink.enqueue('quote', {'id': 2}, symbol='BTC')
        assert len(sink._quote_pending) == 1
    finally:
        writer.release.set()
        assert sink.stop(timeout=2)
    assert [len(b) for b in writer.batches] == [1, 128, 128, 5]
    records = [json.loads(line) for batch in writer.batches for line in batch]
    assert [r['payload']['id'] for r in records[:-1]] == [-1] + list(range(260))
    assert records[-1]['payload']['id'] == 2
    assert not sink._quote_pending
    status = sink.snapshot()
    assert status['accepted'] == status['written'] + status['coalesced'] == 263
    assert status['pending'] == status['write_failed'] == 0


def test_short_batch_write_fail_closed_without_retry_and_tracks_all_rows(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 100000, 100000)
    sink = module.BoundedEventSink(path, capacity=10, writer=writer)
    real_write = module.os.write
    with mock.patch.object(module.os, 'write', side_effect=lambda fd, data: real_write(fd, data[:5])) as write:
        with sink._condition:
            sink.start()
            for i in range(5):
                assert sink.enqueue('fill', {'id': i})
        assert sink.stop(timeout=2)
    assert write.call_count == 1
    assert path.read_bytes() == b'{"con'
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['written'] == 0
    assert status['write_failed'] == 5
    assert status['accepted'] == status['written'] + status['write_failed'] + status['pending']
    assert not writer._quote_only


def test_rotation_failure_keeps_unattempted_batch_tail_pending(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 1, 100000)
    sink = module.BoundedEventSink(path, capacity=10, writer=writer)
    with mock.patch.object(module.os, 'link', side_effect=OSError('rotation failed')):
        with sink._condition:
            sink.start()
            for i in range(5):
                assert sink.enqueue('fill', {'id': i})
        assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['written'] == 1
    assert status['write_failed'] == 1
    assert status['pending'] == 3
    assert status['accepted'] == status['written'] + status['write_failed'] + status['pending']
    assert [entry[0]['payload']['id'] for entry in sink._queue] == [2, 3, 4]


def test_batch_quota_preserves_writable_critical_prefix(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 100000, 2 * len(row()))
    try:
        with pytest.raises(OSError, match='budget exhausted'):
            writer.append_batch([row(i) for i in range(5)])
        assert path.read_bytes() == row(0) + row(1)
        assert writer._batch_written == 2
        assert writer._batch_failed == 1
    finally:
        writer.close()


def test_batch_rolling_quotes_still_fit_hard_quota(tmp_path):
    path = tmp_path / 'events'
    lines = [row(i, 'quote') for i in range(8)]
    writer = module._LocalAppendWriter(path, len(lines[0]), 3 * len(lines[0]))
    try:
        writer.append_batch(lines)
        assert writer._batch_written == 8
        segments = sorted(tmp_path.glob('events.*')) + [path]
        assert sum(p.stat().st_size for p in segments) <= 3 * len(lines[0])
        assert b''.join(p.read_bytes() for p in segments) == b''.join(lines[-3:])
    finally:
        writer.close()


def test_inflight_batch_cannot_mutate_via_quote_index(tmp_path):
    writer = GateWriter()
    sink = module.BoundedEventSink(tmp_path / 'events', capacity=10, writer=writer)
    with sink._condition:
        sink.start()
        assert sink.enqueue('quote', {'id': 0}, symbol='BTC')
        assert sink.enqueue('fill', {'id': 1})
    try:
        assert writer.entered.wait(1)
        status = sink.snapshot()
        assert status['inflight_count'] == 2
        assert not sink._quote_pending
        assert sink.enqueue('quote', {'id': 2}, symbol='BTC')
        assert sink.enqueue('quote', {'id': 3}, symbol='BTC')
        status = sink.snapshot()
        assert status['accepted'] == (status['written'] + status['coalesced']
                                      + status['pending'] + status['inflight_count'])
    finally:
        writer.release.set()
        assert sink.stop(timeout=2)
    assert [json.loads(line)['payload']['id'] for batch in writer.batches
            for line in batch] == [0, 1, 3]


def test_custom_batch_failure_marks_submitted_rows_and_preserves_queue(tmp_path):
    class FailingWriter(GateWriter):
        def append_batch(self, lines):
            super().append_batch(lines)
            raise OSError('custom batch failed')

    writer = FailingWriter()
    sink = module.BoundedEventSink(tmp_path / 'events', capacity=200, writer=writer)
    with sink._condition:
        sink.start()
        for i in range(140):
            assert sink.enqueue('fill', {'id': i})
    try:
        assert writer.entered.wait(1)
    finally:
        writer.release.set()
        assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['write_failed'] == 128
    assert status['pending'] == 12
    assert status['accepted'] == status['write_failed'] + status['pending']
