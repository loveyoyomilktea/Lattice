"""Physical class isolation under one local writer and one disk budget."""
import json
from unittest import mock

import pytest

from runtime_support import bounded_event_sink as module


def row(i, kind='quote'):
    return (json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': kind,
                        'payload': {'id': i}}) + '\n').encode()


def records(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def test_alternating_rows_are_physically_separate_without_tiny_archives(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 4096, 100000)
    lines = [row(i, 'quote' if i % 2 else 'fill') for i in range(100)]
    try:
        with mock.patch.object(module.os, 'write', wraps=module.os.write) as write:
            writer.append_batch(lines)
        segments = [p for p in tmp_path.glob('events*') if p.stat().st_size]
        assert all(len({r['kind'] == 'quote' for r in records(p)}) == 1
                   for p in segments)
        assert len(segments) <= 4
        assert write.call_count <= 4
        for kind in ('quote', 'fill'):
            persisted = [r['payload']['id'] for p in sorted(segments)
                         for r in records(p) if r['kind'] == kind]
            # Channel archive ordering is not cross-class chronology.
            assert sorted(persisted) == list(range(1 if kind == 'quote' else 0, 100, 2))
        assert writer._batch_written == 100
        for i in range(20):
            writer.append_batch([row(100 + i * 2, 'fill'), row(101 + i * 2)])
        segments = [p for p in tmp_path.glob('events*') if p.stat().st_size]
        assert len(segments) <= 5
        assert all(len({r['kind'] == 'quote' for r in records(p)}) == 1
                   for p in segments)
    finally:
        writer.close()


def test_mixed_stream_evicts_closed_quotes_and_preserves_critical(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 300, 3000)
    critical = []
    try:
        for i in range(80):
            kind = 'fill' if i % 10 == 0 else 'quote'
            if kind == 'fill':
                critical.append(i)
            writer.append(row(i, kind))
            assert sum(p.stat().st_size for p in tmp_path.glob('events*')) <= 3000
        assert writer.evicted_segments > 0
        assert writer.evicted_bytes > 0
        persisted = [r for p in tmp_path.glob('events*') for r in records(p)]
        assert sorted(r['payload']['id'] for r in persisted if r['kind'] == 'fill') == critical
        for p in tmp_path.glob('*.owned-quote-v1'):
            assert records(p) and all(r['kind'] == 'quote' for r in records(p))
    finally:
        writer.close()



def test_channel_open_failure_is_fail_closed_without_double_close(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 4096, 100000)
    writer.append(row(0, 'fill'))
    writer.append(row(1))
    sink = module.BoundedEventSink(path, capacity=10, writer=writer)
    real_open = module.os.open

    def fail_channel(name, *args, **kwargs):
        if str(name).endswith('.channel-protected-v1'):
            raise OSError('channel open failed')
        return real_open(name, *args, **kwargs)

    with mock.patch.object(module.os, 'open', side_effect=fail_channel):
        with sink._condition:
            sink.start()
            assert sink.enqueue('fill', {'id': 2})
        assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['write_failed'] == 1
    assert status['close_error_type'] is None
    assert sorted(r['payload']['id'] for p in tmp_path.glob('events*')
                  for r in records(p)) == [0, 1]



def test_restart_evicts_owned_quotes_not_legacy_mixed_or_previous_actives(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 300, 100000)
    for i in range(40):
        writer.append(row(i, 'fill' if i % 10 == 0 else 'quote'))
    writer.close()
    # A misleading suffix never grants eviction permission to mixed bytes.
    mixed = tmp_path / 'events.00000000000000000999.owned-quote-v1'
    mixed.write_bytes(row(-1) + row(-2, 'risk'))
    legacy = tmp_path / 'events.legacy'
    legacy.write_bytes(row(-3))
    protected = {p: p.read_bytes() for p in tmp_path.glob('events*')
                 if not p.name.endswith('owned-quote-v1')}
    protected[mixed] = mixed.read_bytes()
    quotes = [p for p in tmp_path.glob('*.owned-quote-v1') if p != mixed]
    assert quotes
    budget = sum(p.stat().st_size for p in tmp_path.glob('events*'))
    writer = module._LocalAppendWriter(path, 300, budget)
    try:
        for i in range(40, 50):
            writer.append(row(i))
        assert writer.evicted_segments > 0
        assert any(not p.exists() for p in quotes)
        for old, data in protected.items():
            # Active-at-start may move, but its complete bytes survive protected.
            assert any(data in p.read_bytes() for p in tmp_path.glob('events*'))
        for p in tmp_path.glob('*.owned-quote-v1'):
            if p != mixed:
                assert all(r['kind'] == 'quote' for r in records(p))
        assert sum(p.stat().st_size for p in tmp_path.glob('events*')) <= budget
    finally:
        writer.close()


def test_partial_critical_channel_write_preserves_quotes_and_exact_pending_fifo(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, 4096, 100000)
    sink = module.BoundedEventSink(path, capacity=20, writer=writer)
    real_write = module.os.write
    calls = []

    def partial_second(fd, data):
        calls.append(data)
        return real_write(fd, data if len(calls) == 1 else data[:5])

    with mock.patch.object(module.os, 'write', side_effect=partial_second):
        with sink._condition:
            sink.start()
            for i, kind in enumerate(['quote', 'fill', 'quote', 'risk']):
                assert sink.enqueue(kind, {'id': i})
        assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['written'] == 2
    assert status['write_failed'] == 2
    assert status['pending'] == 0
    assert status['accepted'] == status['written'] + status['write_failed']
    assert len(calls) == 2
    assert not writer._quote_only
    quote_segments = list(tmp_path.glob('*.owned-quote-v1'))
    assert len(quote_segments) == 1
    assert [r['payload']['id'] for r in records(quote_segments[0])] == [0, 2]
    assert path.read_bytes() == b'{"con'


def test_failed_partition_restores_only_unattempted_original_fifo(tmp_path):
    path = tmp_path / 'events'
    writer = module._LocalAppendWriter(path, len(row(0)), 100000)
    sink = module.BoundedEventSink(path, capacity=20, writer=writer)
    with mock.patch.object(module.os, 'link', side_effect=OSError('rotate failed')):
        with sink._condition:
            sink.start()
            for i, kind in enumerate(['quote', 'fill', 'quote', 'risk', 'quote']):
                assert sink.enqueue(kind, {'id': i})
        assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['written'] == 1
    assert status['write_failed'] == 1
    assert [pending[0]['payload']['id'] for pending in sink._queue] == [1, 3, 4]
    assert status['accepted'] == status['written'] + status['write_failed'] + status['pending']
