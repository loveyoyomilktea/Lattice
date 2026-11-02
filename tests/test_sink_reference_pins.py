"""Record-linked retention pins: tokens are not durability acknowledgements."""
import json
import time
from pathlib import Path
import pytest
from runtime_support.bounded_event_sink import BoundedEventSink


def sink_at(path, **kwargs):
    return BoundedEventSink(path, capacity=16, segment_policy='ROLLING_RECENT',
                            max_files=3, max_file_bytes=150, **kwargs)


def wait_for(predicate):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.005)
    assert predicate()


def test_queued_pin_is_bound_to_actual_record_and_skips_oldest(tmp_path):
    sink = sink_at(tmp_path / 'events')
    with sink._condition:
        sink.start()
        token = sink.enqueue_referenced('decision', {'id': 0}, reference_identity=('decision', 42))
        assert token is not None
        assert sink.reference_status(token)['state'] == 'pending'
        for i in range(1, 5):
            assert sink.enqueue('fill', {'id': i})
    assert sink.stop(timeout=3)
    assert sink.worker_error is None
    status = sink.reference_status(token)
    assert status['state'] == 'written'
    data = Path(status['segment_path']).read_bytes()
    assert json.loads(data[status['offset']:status['offset'] + status['length']])['payload']['id'] == 0
    assert status['reference_identity'] == ('decision', 42)
    assert status['segment_identity'] == (Path(status['segment_path']).stat().st_dev,
                                           Path(status['segment_path']).stat().st_ino)
    assert [json.loads(Path(p).read_bytes())['payload']['id'] for p in sink._writer.segment_paths] == [0, 3, 4]
    assert len(sink._writer.segment_paths) == 3


def test_all_sealed_pinned_pauses_without_touching_active_and_resumes_after_fence(tmp_path):
    sink = sink_at(tmp_path / 'events')
    with sink._condition:
        sink.start()
        a = sink.enqueue_referenced('decision', {'id': 0}, reference_identity=('decision', 0))
        b = sink.enqueue_referenced('admission', {'id': 1}, reference_identity=('admission', 1))
        assert sink.enqueue('fill', {'id': 2})
        assert sink.enqueue('fill', {'id': 3})
    wait_for(lambda: sink.snapshot()['disk_reason'] == 'NO_DELETABLE_SEGMENTS')
    assert sink.snapshot()['written'] == 3
    assert sink.snapshot()['write_failed'] == 0
    assert sink.worker_error is None
    assert sink._writer._fd is not None
    assert sink.fail_closed
    active = sink._writer.segment_paths[-1]
    assert sink._writer._identities[active] == (Path(active).stat().st_dev, Path(active).stat().st_ino)
    before = {p: Path(p).read_bytes() for p in sink._writer.segment_paths}
    assert len(before) == 3
    with pytest.raises(ValueError):
        sink.unpin_reference(a, terminal=True, late_event_fence=False)
    assert all(Path(p).read_bytes() == data for p, data in before.items())
    sink.unpin_reference(a, terminal=True, late_event_fence=True)
    wait_for(lambda: sink.snapshot()['written'] == 4)
    assert sink.stop(timeout=3)
    assert sink.worker_error is None
    assert not Path(next(iter(before))).exists()
    assert Path(sink.reference_status(b)['segment_path']).exists()
    with pytest.raises(KeyError):
        sink.reference_status(a)


def test_pending_unpin_and_reference_capacity_are_strict(tmp_path):
    sink = sink_at(tmp_path / 'events', max_active_references=1)
    with sink._condition:
        sink.start()
        a = sink.enqueue_referenced('decision', {'id': 0}, reference_identity=('decision', 0))
        with pytest.raises(ValueError):
            sink.unpin_reference(a, terminal=True, late_event_fence=True)
        assert sink.enqueue_referenced('decision', {'id': 1}, reference_identity=('decision', 1)) is None
        assert sink.snapshot()['accepted'] == 1
    assert sink.stop(timeout=3)
    sink.unpin_reference(a, terminal=True, late_event_fence=True)
    with pytest.raises(KeyError):
        sink.unpin_reference(a, terminal=True, late_event_fence=True)


def test_token_from_other_sink_cannot_release_evidence(tmp_path):
    a, b = sink_at(tmp_path / 'a'), sink_at(tmp_path / 'b')
    a.start()
    token = a.enqueue_referenced('decision', {}, reference_identity=('decision', 9))
    assert a.stop(timeout=3)
    with pytest.raises(KeyError):
        b.unpin_reference(token, terminal=True, late_event_fence=True)
    assert a.reference_status(token)['state'] == 'written'


def test_canonical_order_id_api_pins_before_worker_and_requires_fence(tmp_path):
    sink = sink_at(tmp_path / 'events')
    with sink._condition:
        sink.start()
        token = sink.enqueue_pinned('decision_order_link', {'id': 0}, reference_id='order-17')
        assert sink.reference_status(token)['state'] == 'pending'
    wait_for(lambda: sink.reference_status(token)['state'] == 'written')
    with pytest.raises(ValueError):
        sink.release_reference(token, terminal=False, late_event_fence=True)
    sink.release_reference(token, terminal=True, late_event_fence=True)
    assert sink.stop(timeout=3)


def test_stop_while_all_pinned_retains_unwritten_row_without_false_failure(tmp_path):
    sink = sink_at(tmp_path / 'events')
    with sink._condition:
        sink.start()
        for i in range(3):
            assert sink.enqueue_pinned('decision', {'id': i}, reference_id=f'order-{i}')
        assert sink.enqueue('fill', {'id': 3})
    wait_for(lambda: sink.snapshot()['write_paused'])
    assert sink.stop(timeout=3)
    status = sink.snapshot()
    assert status['written'] == 3 and status['pending'] == 1
    assert status['write_failed'] == 0 and sink.worker_error is None
    assert status['disk_reason'] == 'NO_DELETABLE_SEGMENTS'
    assert len(sink._references) == 3


def test_old_session_namespace_is_untouched(tmp_path):
    prior = tmp_path / 'old-session'
    prior.write_bytes(b'old critical evidence')
    sink = sink_at(tmp_path / 'new-session')
    sink.start()
    for i in range(9):
        assert sink.enqueue('fill', {'id': i})
    assert sink.stop(timeout=3)
    assert prior.read_bytes() == b'old critical evidence'
    assert sink.worker_error is None


def test_short_write_keeps_actual_segment_pinned_and_forbids_release(tmp_path, monkeypatch):
    from runtime_support import bounded_event_sink as module
    real_write = module.os.write
    def short(fd, data):
        if data.startswith(b'{"contract": "OBSERVATION_QUEUE_V1"'):
            return real_write(fd, data[:5])
        return real_write(fd, data)
    monkeypatch.setattr(module.os, 'write', short)
    sink = sink_at(tmp_path / 'events')
    sink.start()
    token = sink.enqueue_pinned('decision', {'id': 0}, reference_id='order-short')
    assert sink.stop(timeout=3)
    status = sink.reference_status(token)
    assert status['state'] == 'failed'
    assert Path(status['segment_path']).read_bytes() == b'{"con'
    with pytest.raises(ValueError):
        sink.release_reference(token, terminal=True, late_event_fence=True)
    assert sink.fail_closed


def test_duplicate_native_identity_is_independent_not_a_pin_overwrite(tmp_path):
    sink = sink_at(tmp_path / 'events')
    with sink._condition:
        sink.start()
        a = sink.enqueue_pinned('decision', {'id': 0}, reference_id='same-order')
        b = sink.enqueue_pinned('admission', {'id': 1}, reference_id='same-order')
    assert sink.stop(timeout=3)
    assert a is not b
    sink.release_reference(a, terminal=True, late_event_fence=True)
    assert sink.reference_status(b)['state'] == 'written'




@pytest.mark.parametrize('identity', [None, '', True, {}, ('',), ('x',) * 9, 2**129])
def test_invalid_reference_identity_never_enqueues(tmp_path, identity):
    sink = sink_at(tmp_path / 'events')
    sink.start()
    with pytest.raises(ValueError):
        sink.enqueue_pinned('decision', {}, reference_id=identity)
    assert sink.stop(timeout=3)
    assert sink.snapshot()['accepted'] == 0


def test_pin_api_rejects_legacy_unmapped_writer(tmp_path):
    sink = BoundedEventSink(tmp_path / 'events', capacity=2)
    with pytest.raises(ValueError):
        sink.enqueue_pinned('decision', {}, reference_id='order')
    assert not list(tmp_path.iterdir())
