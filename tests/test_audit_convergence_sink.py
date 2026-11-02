"""N09: finite disk budget, conservative ownership and evidence retention."""
import json
from pathlib import Path
from unittest import mock

from runtime_support.bounded_event_sink import BoundedEventSink


def row(kind='quote', sequence=0):
    return (json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': kind,
                        'symbol': None, 'payload': {'id': sequence},
                        'coalesced_count': 0}) + '\n').encode()


def run(path, kinds, budget, segment=None):
    sink = BoundedEventSink(path, capacity=100, max_total_bytes=budget,
                            max_file_bytes=segment or len(row()))
    sink.start()
    for i, kind in enumerate(kinds):
        sink.enqueue(kind, {'id': i})
    assert sink.stop(timeout=2)
    return sink


def segments(path):
    return sorted(path.parent.glob(path.name + '.*')) + [path]


def total(path):
    return sum(p.stat().st_size for p in segments(path))


def test_disk_budget_rejects_oversized_critical_without_partial_record(tmp_path):
    path = tmp_path / 'events.jsonl'
    sink = run(path, ['fill'], len(row('fill')) - 1)
    assert sink.fail_closed
    assert sink.snapshot()['written'] == 0
    assert sink.snapshot()['write_failed'] == 1
    assert total(path) == 0


def test_quote_rolling_evicts_oldest_closed_owned_segments(tmp_path):
    path = tmp_path / 'events.jsonl'
    sink = run(path, ['quote'] * 8, 3 * len(row()))
    assert not sink.fail_closed
    assert total(path) <= 3 * len(row())
    rows = [json.loads(line) for p in segments(path) for line in p.read_bytes().splitlines()]
    assert [r['payload']['id'] for r in rows] == [5, 6, 7]
    assert sink.snapshot()['disk_evicted_segments'] == 5
    assert sink.snapshot()['disk_evicted_bytes'] == 5 * len(row())


def test_restart_recognizes_owned_quote_archives_but_protects_existing_active(tmp_path):
    path = tmp_path / 'events.jsonl'
    first = run(path, ['quote'] * 3, 3 * len(row()))
    assert not first.fail_closed
    current = path.read_bytes()
    again = run(path, ['quote'] * 2, 3 * len(row()))
    assert not again.fail_closed
    assert total(path) <= 3 * len(row())
    assert current in [p.read_bytes() for p in segments(path)]
    assert again.snapshot()['disk_evicted_segments'] == 2


def test_history_counts_toward_budget_and_is_never_deleted(tmp_path):
    path = tmp_path / 'events.jsonl'
    historical = Path(str(path) + '.00000000000000000007')
    historical.write_bytes(row())
    path.write_bytes(row('fill'))
    before = path.read_bytes()
    sink = run(path, ['fill'], len(row()) + len(before))
    assert sink.fail_closed
    assert historical.read_bytes() == row()
    assert before in [p.read_bytes() for p in segments(path)]
    assert total(path) == len(row()) + len(before)


def test_critical_segments_and_current_active_are_not_evicted(tmp_path):
    path = tmp_path / 'events.jsonl'
    sink = run(path, ['fill', 'risk', 'fill'], 2 * len(row('fill')))
    assert sink.fail_closed
    rows = [json.loads(line) for p in segments(path) for line in p.read_bytes().splitlines()]
    assert [r['kind'] for r in rows] == ['fill', 'risk']
    assert sink.snapshot()['written'] == 2
    assert sink.snapshot()['write_failed'] == 1
    assert sink.snapshot()['disk_evicted_segments'] == 0


def test_budget_configuration_is_bounded_positive_integer(tmp_path):
    import unittest
    for value in (0, -1, True, 1.5, None):
        with unittest.TestCase().assertRaises(ValueError):
            BoundedEventSink(tmp_path / 'events', capacity=1, max_total_bytes=value)
    assert not list(tmp_path.iterdir())


def test_truncated_owned_quote_archive_is_protected(tmp_path):
    path = tmp_path / 'events.jsonl'
    archive = Path(str(path) + '.00000000000000000001.owned-quote-v1')
    archive.write_bytes(row().rstrip(b'\n'))
    sink = run(path, ['fill'], len(row()))
    assert sink.fail_closed
    assert archive.read_bytes() == row().rstrip(b'\n')


def test_active_quote_is_not_deleted_to_make_room(tmp_path):
    path = tmp_path / 'events.jsonl'
    sink = run(path, ['quote', 'fill'], len(row()))
    assert sink.fail_closed
    assert path.read_bytes() == row()
    assert sink.snapshot()['disk_evicted_segments'] == 0


def test_atomic_rotation_failure_keeps_active_path_and_evidence(tmp_path):
    path = tmp_path / 'events.jsonl'
    path.write_bytes(row('fill'))
    with mock.patch('runtime_support.bounded_event_sink.os.replace', side_effect=OSError('replace failed')):
        sink = run(path, ['fill'], 4 * len(row()), segment=1)
    assert sink.fail_closed
    assert path.read_bytes() == row('fill')
    assert sink.snapshot()['written'] == 0
    assert not list(tmp_path.glob('.observation-rotate-*'))


def test_eviction_failure_latches_and_retains_critical_evidence(tmp_path):
    path = tmp_path / 'events.jsonl'
    assert not run(path, ['quote'] * 3, 3 * len(row())).fail_closed
    with mock.patch('runtime_support.bounded_event_sink.os.unlink', side_effect=OSError('eviction failed')):
        sink = run(path, ['fill'], 3 * len(row()))
    assert sink.fail_closed
    assert sink.snapshot()['write_failed'] == 1
    assert total(path) == 3 * len(row())


def test_critical_segment_remains_protected_after_restart(tmp_path):
    path = tmp_path / 'events.jsonl'
    first = run(path, ['fill', 'quote'], 2 * len(row()))
    assert not first.fail_closed
    before = {p.name: p.read_bytes() for p in segments(path)}
    again = run(path, ['fill'], 2 * len(row()))
    assert again.fail_closed
    assert {p.name: p.read_bytes() for p in segments(path)} == before


def load_tests(loader, tests, pattern):
    """Keep these file/thread proofs runnable without optional pytest."""
    import tempfile
    import unittest
    suite = unittest.TestSuite()
    for name, test in sorted(globals().items()):
        if name.startswith('test_') and callable(test):
            def execute(test=test):
                with tempfile.TemporaryDirectory() as directory:
                    test(Path(directory))
            suite.addTest(unittest.FunctionTestCase(execute, description=name))
    return suite
