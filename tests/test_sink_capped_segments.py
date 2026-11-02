"""Explicit policies for one FIFO observation stream; no default policy switch."""
import json
from pathlib import Path
import pytest
from runtime_support import bounded_event_sink as m


def row(i=0, kind='fill'):
    return (json.dumps({'kind': kind, 'id': i}) + '\n').encode()


def test_cap_stop_fills_exactly_three_files_then_latches(tmp_path):
    path = tmp_path / 'events'
    lines = [row(i, 'fill' if i % 2 else 'quote') for i in range(4)]
    limit = max(map(len, lines))
    writer = m._CappedSegmentsWriter(path, limit, 3, 'CAP_STOP')
    try:
        with pytest.raises(OSError, match='cap'):
            writer.append_batch(lines)
        assert writer._batch_written == 3
        assert writer._batch_failed == 1
        assert writer._batch_completed_indices == [0, 1, 2]
        assert writer._batch_failed_indices == [3]
        assert b''.join(Path(p).read_bytes() for p in writer.segment_paths) == b''.join(lines[:3])
        assert len(writer.segment_paths) == 3
        assert writer.evicted_segments == 0
        with pytest.raises(OSError):
            writer.append(row())
    finally:
        writer.close()


def test_rolling_explicitly_expires_critical_sealed_segments(tmp_path):
    lines = [row(i) for i in range(9)]
    writer = m._CappedSegmentsWriter(tmp_path / 'events', len(lines[0]), 3, 'ROLLING_RECENT')
    try:
        writer.append_batch(lines)
        assert len(writer.segment_paths) == 3
        assert b''.join(Path(p).read_bytes() for p in writer.segment_paths) == b''.join(lines[-3:])
        assert writer.evicted_segments == 6
        assert writer.evicted_bytes == sum(map(len, lines[:6]))
        assert writer.lifetime_bytes == sum(map(len, lines))
        manifest = json.loads(Path(writer.manifest_path).read_text())
        assert manifest['policy'] == 'ROLLING_RECENT'
        assert manifest['session']
        assert 'payload' not in manifest
        assert len(manifest['segments']) == 3
    finally:
        writer.close()


@pytest.mark.parametrize('suffix', ['', '.foreign', '.00000000000000000001.capped-v1', '.manifest.json'])
@pytest.mark.parametrize('symlink', [False, True])
def test_preexisting_namespace_never_adopted_or_deleted(tmp_path, suffix, symlink):
    foreign = tmp_path / ('events' + suffix)
    target = tmp_path / 'outside'
    target.write_bytes(b'protected')
    if symlink:
        foreign.symlink_to(target)
    else:
        foreign.write_bytes(b'protected')
    with pytest.raises(OSError):
        m._CappedSegmentsWriter(tmp_path / 'events', 40, 3, 'ROLLING_RECENT')
    assert foreign.read_bytes() == b'protected'
    assert target.read_bytes() == b'protected'


def test_sink_explicit_policy_fifo_snapshot_and_full_cap(tmp_path):
    sink = m.BoundedEventSink(tmp_path / 'events', capacity=10,
                              segment_policy='CAP_STOP', max_files=3, max_file_bytes=140)
    with sink._condition:
        sink.start()
        for i in range(6):
            assert sink.enqueue('fill' if i % 2 else 'quote', {'id': i}, symbol='BTC')
    assert sink.stop(timeout=2)
    status = sink.snapshot()
    assert status['fail_closed']
    assert status['written'] == 3
    assert status['write_failed'] == 1
    assert status['pending'] == 2
    assert status['coalesced'] == 0
    assert status['disk_files'] == 3
    assert status['disk_bytes'] == status['disk_lifetime_bytes']
    assert status['disk_reason'] == 'cap_exhausted'
    assert status['max_total_bytes'] == 420
    assert status['segment_policy'] == 'CAP_STOP'
    assert [json.loads(Path(p).read_bytes())['payload']['id']
            for p in sink._writer.segment_paths] == [0, 1, 2]


@pytest.mark.parametrize('policy', ['', 'rolling_recent', True])
def test_policy_requires_explicit_valid_choice(tmp_path, policy):
    with pytest.raises(ValueError):
        m.BoundedEventSink(tmp_path / 'events', capacity=10, segment_policy=policy)


def test_capped_row_rejected_before_enqueue(tmp_path):
    sink = m.BoundedEventSink(tmp_path / 'events', capacity=10,
                              segment_policy='CAP_STOP', max_files=3, max_file_bytes=20)
    with pytest.raises(ValueError):
        sink.enqueue('fill', {'id': 0})
    assert sink.fail_closed
    assert not list(tmp_path.iterdir())


def test_explicit_capped_defaults_512_mib_three_files_legacy_unchanged(tmp_path):
    capped = m.BoundedEventSink(tmp_path / 'new', capacity=2, segment_policy='CAP_STOP')
    legacy = m.BoundedEventSink(tmp_path / 'old', capacity=2)
    assert capped.snapshot()['max_file_bytes'] == 512 * 1024 * 1024
    assert capped.snapshot()['max_files'] == 3
    assert legacy.snapshot()['max_file_bytes'] == 16 * 1024 * 1024
    assert legacy.snapshot()['max_total_bytes'] == 64 * 1024 * 1024
    assert not list(tmp_path.iterdir())


def test_short_write_never_retries_and_preserves_batch_progress(tmp_path, monkeypatch):
    writer = m._CappedSegmentsWriter(tmp_path / 'events', 1000, 3, 'CAP_STOP')
    real_write = m.os.write
    calls = []
    def short(fd, data):
        calls.append(data)
        return real_write(fd, data if len(calls) == 1 else data[:5])
    monkeypatch.setattr(m.os, 'write', short)
    lines = [row(i) for i in range(4)]
    try:
        with pytest.raises(OSError, match='incomplete'):
            writer.append_batch(lines)
        assert len(calls) == 2
        assert writer._batch_written == 1
        assert writer._batch_failed == 1
        assert writer._batch_completed_indices == [0]
        assert writer._batch_failed_indices == [1]
        assert writer.lifetime_bytes == len(lines[0]) + 5
        assert Path(writer.segment_paths[0]).read_bytes() == lines[0] + lines[1][:5]
    finally:
        writer.close()


@pytest.mark.parametrize('mutation', ['symlink', 'replace', 'hardlink', 'foreign', 'append'])
def test_rolling_never_deletes_changed_or_foreign_namespace(tmp_path, mutation):
    writer = m._CappedSegmentsWriter(tmp_path / 'events', len(row()), 3, 'ROLLING_RECENT')
    target = tmp_path / 'target'
    target.write_bytes(b'foreign')
    try:
        writer.append_batch([row(i) for i in range(3)])
        oldest = Path(writer.segment_paths[0])
        if mutation in ('symlink', 'replace'):
            oldest.unlink()
            if mutation == 'symlink':
                oldest.symlink_to(target)
            else:
                oldest.write_bytes(b'foreign')
        elif mutation == 'hardlink':
            m.os.link(oldest, tmp_path / 'external-link')
        elif mutation == 'append':
            with oldest.open('ab') as stream:
                stream.write(b'extra')
        else:
            (tmp_path / 'events.foreign').write_bytes(b'foreign')
        before = oldest.read_bytes()
        with pytest.raises(OSError):
            writer.append(row(4))
        assert oldest.read_bytes() == before
        assert target.read_bytes() == b'foreign'
        assert writer.evicted_segments == 0
    finally:
        writer.close()


@pytest.mark.parametrize('policy', ['CAP_STOP', 'ROLLING_RECENT'])
def test_oversized_row_rejected_without_rotation_or_deletion(tmp_path, policy):
    writer = m._CappedSegmentsWriter(tmp_path / 'events', 5, 3, policy)
    try:
        with pytest.raises(OSError, match='exceeds'):
            writer.append(b'123456')
        assert writer.segment_paths == [str(tmp_path / 'events')]
        assert Path(writer.segment_paths[0]).stat().st_size == 0
        assert writer.lifetime_bytes == writer.evicted_bytes == 0
        assert writer._reason == 'oversized_row'
    finally:
        writer.close()


def test_rolling_one_file_closes_old_active_before_eviction(tmp_path):
    writer = m._CappedSegmentsWriter(tmp_path / 'events', len(row()), 1, 'ROLLING_RECENT')
    try:
        writer.append_batch([row(0), row(1), row(2)])
        assert len(writer.segment_paths) == 1
        assert Path(writer.segment_paths[0]).read_bytes() == row(2)
        assert writer.evicted_segments == 2
    finally:
        writer.close()


def test_sink_short_write_accounts_prefix_failed_row_and_fifo_tail(tmp_path, monkeypatch):
    sink = m.BoundedEventSink(tmp_path / 'events', capacity=10, segment_policy='CAP_STOP')
    real_write = m.os.write
    data_calls = []
    def short(fd, data):
        if data.startswith(b'{"contract": "OBSERVATION_QUEUE_V1"'):
            data_calls.append(data)
            if len(data_calls) == 2:
                return real_write(fd, data[:5])
        return real_write(fd, data)
    monkeypatch.setattr(m.os, 'write', short)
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
    assert status['disk_bytes'] == status['disk_lifetime_bytes'] == len(data_calls[0]) + 5
    assert status['fail_closed'] and status['disk_reason'] == 'write_failed'
    assert len(data_calls) == 2
    assert [r['payload']['id'] for r, _ in sink._queue] == [2, 3, 4]
