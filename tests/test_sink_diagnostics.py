"""Status uses the original bounded queue and actual file writer."""
import json

import pytest

from runtime_support.bounded_event_sink import BoundedEventSink


def test_status_persists_through_actual_rolling_writer(tmp_path):
    path = tmp_path / 'events.jsonl'
    sink = BoundedEventSink(path, capacity=4, segment_policy='ROLLING_RECENT')
    payload = {'event': 'status', 'nested': {'ready': True}}
    sink.start()
    try:
        assert sink.enqueue_diagnostic('status', payload)
        payload['nested']['ready'] = False
    finally:
        assert sink.stop(timeout=3)
    rows = [json.loads(line) for segment in sink._writer.segment_paths
            for line in open(segment).read().splitlines()]
    assert len(rows) == 1
    assert rows[0]['kind'] == 'status'
    assert rows[0]['payload'] == {'event': 'status', 'nested': {'ready': True}}
    assert sink.snapshot()['written'] == 1
    assert sink.snapshot()['max_file_bytes'] == 512 * 1024 * 1024
    assert sink.snapshot()['max_files'] == 3
    assert sink.worker_error is None
    assert not sink.fail_closed


@pytest.mark.parametrize('policy', [None, 'ROLLING_RECENT'])
def test_diagnostic_backlog_coalesces_and_rejects_without_critical_latch(tmp_path, policy):
    sink = BoundedEventSink(tmp_path / 'events', capacity=2, segment_policy=policy)
    try:
        with sink._condition:
            sink.start()
            assert sink.enqueue('accepted', {'id': 1})
            assert sink.enqueue_diagnostic('status', {'sequence': 0})
            for i in range(1, 101):
                assert sink.enqueue_diagnostic('status', {'sequence': i})
            assert sink.snapshot()['pending'] == 2
            assert sink.snapshot()['coalesced'] == 100
            assert not sink.enqueue_diagnostic('status', {}, symbol='other')
            assert sink.snapshot()['diagnostic_rejected'] == 1
            assert sink.snapshot()['critical_rejected'] == 0
            assert not sink.fail_closed
    finally:
        assert sink.stop(timeout=3)
    assert sink.worker_error is None
    if policy:
        paths = sink._writer.segment_paths
    else:
        paths = [str(p) for p in tmp_path.iterdir()]
    rows = [json.loads(line) for p in paths for line in open(p).read().splitlines()]
    assert sorted(row['kind'] for row in rows) == ['accepted', 'status']
    status = next(row for row in rows if row['kind'] == 'status')
    assert status['payload']['sequence'] == 100
    assert status['coalesced_count'] == 100
    assert not sink._quote_pending


def test_diagnostic_invalid_and_lifecycle_rejections_are_noncritical(tmp_path):
    sink = BoundedEventSink(tmp_path / 'events', capacity=1)
    assert not sink.enqueue_diagnostic('status', {})
    with pytest.raises(ValueError):
        sink.enqueue_diagnostic('status', {'api_key': 'forbidden'})
    assert not sink.fail_closed
    assert sink.stop(timeout=1)
    assert not sink.enqueue_diagnostic('status', {})
    assert not sink.fail_closed


@pytest.mark.parametrize('kind', ['accepted', 'fill', 'lifecycle', 'decision'])
def test_diagnostic_api_cannot_downgrade_critical_evidence(tmp_path, kind):
    sink = BoundedEventSink(tmp_path / 'events', capacity=1)
    with pytest.raises(ValueError):
        sink.enqueue_diagnostic(kind, {})
    assert sink.snapshot()['accepted'] == 0
    assert not sink.enqueue(kind, {})
    assert sink.fail_closed
