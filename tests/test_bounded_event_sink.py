"""Local OBSERVATION_QUEUE_V1 proofs with real files and real worker threads."""
import importlib
import importlib.util
import json
import threading
import time
import pathlib
import tempfile
import unittest
from unittest import mock


class SinkTests(unittest.TestCase):
    def test_rotation_preserves_critical_records_within_default_total_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=100, max_file_bytes=300)
            sink.start()
            try:
                for sequence in range(50):
                    self.assertTrue(sink.enqueue('fill', {'id': sequence}))
            finally:
                self.assertTrue(sink.stop(timeout=2))
            archives = sorted(path.parent.glob('events.jsonl.*'))
            self.assertGreater(len(archives), 10)
            segments = archives + [path]
            rows = []
            for segment in segments:
                data = segment.read_bytes()
                self.assertTrue(data.endswith(b'\n'))
                self.assertLessEqual(len(data), 300)
                rows.extend(json.loads(line) for line in data.splitlines())
            self.assertEqual([row['payload']['id'] for row in rows], list(range(50)))
            self.assertEqual(sink.snapshot()['written'], 50)
            self.assertEqual(sink.snapshot()['pending'], 0)
            self.assertTrue(sink.snapshot()['closed'])
            self.assertFalse(sink.snapshot()['worker_alive'])
            self.assertIsNone(sink.worker_error)
            self.assertFalse(sink.fail_closed)
            self.assertTrue(sink.stop(timeout=0))

    def test_rotation_restart_keeps_archives_and_continues_chronological_names(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            archive = path.with_name(path.name + '.00000000000000000007')
            archive.write_bytes(b'{"id": "older"}\n')
            path.write_bytes(b'{"id": "previous"}\n')
            sink = sink_type()(path, capacity=2, max_file_bytes=150)
            sink.start()
            self.assertTrue(sink.enqueue('fill', {'id': 'new', 'data': 'x' * 40}))
            self.assertTrue(sink.stop(timeout=1))
            self.assertIsNone(sink.worker_error)
            self.assertEqual(archive.read_bytes(), b'{"id": "older"}\n')
            segments = sorted(path.parent.glob('events.jsonl.*')) + [path]
            rows = [json.loads(line) for segment in segments
                    for line in segment.read_bytes().splitlines()]
            self.assertEqual(rows[0], {'id': 'older'})
            self.assertEqual(rows[1], {'id': 'previous'})
            self.assertEqual(rows[2]['payload']['id'], 'new')
            # The active file itself must remain appendable on a later run.
            again = sink_type()(path, capacity=1, max_file_bytes=150)
            again.start()
            self.assertTrue(again.enqueue('fill', {'id': 'last'}))
            self.assertTrue(again.stop(timeout=1))
            self.assertIsNone(again.worker_error)
            segments = sorted(path.parent.glob('events.jsonl.*')) + [path]
            rows = [json.loads(line) for segment in segments
                    for line in segment.read_bytes().splitlines()]
            self.assertEqual([row.get('payload', row)['id'] for row in rows],
                             ['older', 'previous', 'new', 'last'])

    def test_rotation_limit_is_positive_integer_before_any_file_io(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            for limit in (0, -1, True, 1.5, None):
                with self.subTest(limit=limit), self.assertRaises(ValueError):
                    sink_type()(path, capacity=1, max_file_bytes=limit)
            self.assertFalse(path.exists())

    def test_default_rotation_bounds_segments_at_sixteen_mib(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=300)
            sink.start()
            try:
                for sequence in range(285):
                    self.assertTrue(sink.enqueue('fill', {'id': sequence, 'data': 'x' * 60000}))
            finally:
                self.assertTrue(sink.stop(timeout=5))
            segments = sorted(path.parent.glob('events.jsonl.*')) + [path]
            self.assertEqual(len(segments), 2)
            ids = []
            for segment in segments:
                self.assertLessEqual(segment.stat().st_size, 16 * 1024 * 1024)
                ids.extend(json.loads(line)['payload']['id'] for line in segment.read_bytes().splitlines())
            self.assertEqual(ids, list(range(285)))
            self.assertIsNone(sink.worker_error)

    def test_exact_size_boundary_keeps_complete_rows_together(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            row = (json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': 'fill',
                               'symbol': None, 'payload': {'id': 0},
                               'coalesced_count': 0}) + '\n').encode()
            sink = sink_type()(path, capacity=3, max_file_bytes=2 * len(row))
            sink.start()
            for sequence in range(3):
                self.assertTrue(sink.enqueue('fill', {'id': sequence}))
            self.assertTrue(sink.stop(timeout=1))
            segments = sorted(path.parent.glob('events.jsonl.*')) + [path]
            self.assertEqual([segment.stat().st_size for segment in segments],
                             [2 * len(row), len(row)])
            self.assertEqual([json.loads(line)['payload']['id'] for segment in segments
                              for line in segment.read_bytes().splitlines()], [0, 1, 2])

    def test_event_larger_than_segment_limit_is_preserved_whole(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=3, max_file_bytes=1)
            sink.start()
            for sequence in range(3):
                self.assertTrue(sink.enqueue('fill', {'id': sequence}))
            self.assertTrue(sink.stop(timeout=1))
            segments = sorted(path.parent.glob('events.jsonl.*')) + [path]
            self.assertEqual(len(segments), 3)
            self.assertEqual([json.loads(segment.read_bytes())['payload']['id']
                              for segment in segments], [0, 1, 2])
            self.assertIsNone(sink.worker_error)

    def test_rotation_failure_preserves_previous_file_and_latches_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            original = b'{"previous":true}\n'
            path.write_bytes(original)
            sink = sink_type()(path, capacity=1, max_file_bytes=1)
            # Filesystem failure injection; the worker, file writes, and drain
            # remain real. No event may be reported written after this error.
            with mock.patch('runtime_support.bounded_event_sink.os.link', side_effect=OSError('rotation failed')):
                sink.start()
                self.assertTrue(sink.enqueue('fill', {'id': 0}))
                self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(path.read_bytes(), original)
            self.assertTrue(sink.fail_closed)
            self.assertIsInstance(sink.worker_error, OSError)
            self.assertEqual(sink.snapshot()['written'], 0)
            self.assertEqual(sink.snapshot()['write_failed'], 1)
            self.assertTrue(sink.snapshot()['closed'])

    def test_custom_writer_retains_ownership_with_rotation_configured(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            writer = ControlledWriter(path)
            writer.release.set()
            sink = sink_type()(path, capacity=3, writer=writer, max_file_bytes=1)
            sink.start()
            for sequence in range(3):
                self.assertTrue(sink.enqueue('fill', {'id': sequence}))
            self.assertTrue(sink.stop(timeout=1))
            self.assertEqual([json.loads(line)['payload']['id']
                              for line in path.read_bytes().splitlines()], [0, 1, 2])
            self.assertEqual(list(path.parent.glob('events.jsonl.*')), [])
            self.assertEqual(writer.close_count, 1)
            self.assertIsNone(sink.worker_error)

    def test_close_error_is_visible_and_close_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            class FailingCloseWriter(ControlledWriter):
                def close(self):
                    super().close()
                    raise OSError('synthetic-close-detail-do-not-log')
            writer = FailingCloseWriter(path)
            writer.release.set()
            sink = sink_type()(path, capacity=1, writer=writer)
            sink.start()
            self.assertTrue(sink.enqueue('fill', {}))
            self.assertTrue(sink.stop(timeout=1))
            self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(writer.close_count, 1)
            self.assertEqual(sink.snapshot()['close_error_type'], 'OSError')
            self.assertTrue(sink.fail_closed)
            self.assertNotIn('synthetic-close-detail', repr(sink.snapshot()))

    def test_concurrent_producers_preserve_all_accepted_critical_events(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=200)
            sink.start()
            accepted = []
            def produce(producer):
                for sequence in range(25):
                    accepted.append(sink.enqueue('fill', {'id': [producer, sequence]}))
            threads = [threading.Thread(target=produce, args=(i,)) for i in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(1)
                self.assertFalse(thread.is_alive())
            self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(accepted, [True] * 100)
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            self.assertEqual({tuple(row['payload']['id']) for row in rows},
                             {(i, j) for i in range(4) for j in range(25)})
            self.assertEqual(sink.snapshot()['written'], 100)
            self.assertFalse(sink.fail_closed)

    def test_default_writer_appends_detached_jsonl_without_starting_on_init(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'observations.jsonl'
            path.write_text('{"existing":true}\n')
            sink = sink_type()(path, capacity=2)
            self.assertFalse(sink.snapshot()['worker_alive'])
            self.assertFalse(sink.enqueue('quote', {}, symbol='BTC'))
            self.assertEqual(path.read_text(), '{"existing":true}\n')
            sink.start()
            with self.assertRaises(RuntimeError):
                sink.start()
            payload = {'nested': [10]}
            self.assertTrue(sink.enqueue('risk', payload))
            payload['nested'][0] = 999
            self.assertTrue(sink.stop(timeout=1))
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            self.assertEqual(rows, [{'existing': True}, {
                'contract': 'OBSERVATION_QUEUE_V1', 'kind': 'risk', 'symbol': None,
                'payload': {'nested': [10]}, 'coalesced_count': 0}])
            self.assertEqual(sink.snapshot()['written'], 1)
            self.assertIsNone(sink.worker_error)
            with self.assertRaises(RuntimeError):
                sink.start()

    def test_capacity_is_explicit_positive_integer(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            with self.assertRaises(TypeError):
                sink_type()(path)
            for capacity in (0, -1, True, 1.5, None):
                with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                    sink_type()(path, capacity=capacity)
            self.assertFalse(path.exists())

    def test_stop_before_start_and_timeout_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=1)
            for timeout in (-1, float('inf'), float('nan'), None, True):
                with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                    sink.stop(timeout=timeout)
            self.assertTrue(sink.stop(timeout=0))
            self.assertFalse(path.exists())
            with self.assertRaises(RuntimeError):
                sink.start()

    def test_open_failure_is_visible_and_latched(self):
        with tempfile.TemporaryDirectory() as directory:
            sink = sink_type()(pathlib.Path(directory) / 'missing' / 'events', capacity=1)
            sink.start()
            self.assertTrue(sink.stop(timeout=1))
            self.assertTrue(sink.fail_closed)
            self.assertIsInstance(sink.worker_error, FileNotFoundError)
            self.assertFalse(sink.enqueue('fill', {}))

    def test_credentials_invalid_payload_and_oversize_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = sink_type()(path, capacity=2, max_event_bytes=512)
            sink.start()
            for payload in ({'nested': {'api_key': 'FORBIDDEN_TEST_VALUE'}},
                            {'password': 'FORBIDDEN_TEST_VALUE'}, {'x': float('nan')},
                            {'x': float('inf')}, {'x': 'x' * 600}):
                with self.subTest(payload_type=type(payload)), self.assertRaises(ValueError) as raised:
                    sink.enqueue('fill', payload)
                self.assertNotIn('FORBIDDEN_TEST_VALUE', str(raised.exception))
            self.assertTrue(sink.fail_closed)
            self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(path.read_bytes(), b'')
            self.assertEqual(sink.snapshot()['invalid_rejected'], 5)
            self.assertNotIn('FORBIDDEN_TEST_VALUE', repr(sink.snapshot()))
            with self.assertRaises(AttributeError):
                sink.fail_closed = False

    def test_stop_deadline_joins_real_thread_and_closes_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            writer = ControlledWriter(path)
            sink = sink_type()(path, capacity=1, writer=writer)
            sink.start()
            try:
                self.assertTrue(sink.enqueue('fill', {}))
                self.assertTrue(writer.entered.wait(1))
                before = time.monotonic()
                self.assertFalse(sink.stop(timeout=0.02))
                self.assertLess(time.monotonic() - before, 0.2)
                self.assertTrue(sink.snapshot()['worker_alive'])
                self.assertTrue(sink.fail_closed)
                self.assertFalse(sink.enqueue('risk', {}))
                self.assertEqual(writer.close_count, 0)
            finally:
                writer.release.set()
                self.assertTrue(sink.stop(timeout=1))
            self.assertFalse(sink.snapshot()['worker_alive'])
            self.assertTrue(sink.stop(timeout=0))
            self.assertEqual(writer.close_count, 1)

    def test_writer_exception_is_visible_without_logging_exception_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            writer = ControlledWriter(path)
            writer.file.close()  # Real failed file write, no mocked sink state.
            writer.release.set()
            sink = sink_type()(path, capacity=1, writer=writer)
            sink.start()
            self.assertTrue(sink.enqueue('fill', {}))
            self.assertTrue(writer.entered.wait(1))
            self.assertTrue(sink.stop(timeout=1))
            self.assertTrue(sink.fail_closed)
            self.assertIsInstance(sink.worker_error, ValueError)
            self.assertEqual(sink.snapshot()['worker_error_type'], 'ValueError')
            self.assertEqual(sink.snapshot()['written'], 0)
            self.assertEqual(sink.snapshot()['write_failed'], 1)
            self.assertFalse(sink.enqueue('risk', {}))
            self.assertEqual(writer.close_count, 1)

    def test_quote_coalesces_detached_payload_and_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            writer = ControlledWriter(path)
            sink = sink_type()(path, capacity=1, writer=writer)
            sink.start()
            try:
                self.assertTrue(sink.enqueue('fill', {'id': 0}))
                self.assertTrue(writer.entered.wait(1))
                payload = {'price': [1]}
                self.assertTrue(sink.enqueue('quote', payload, symbol='BTC'))
                payload['price'][0] = 999
                self.assertTrue(sink.enqueue('quote', {'price': [2]}, symbol='BTC'))
                self.assertFalse(sink.enqueue('quote', {}, symbol='ETH'))
                self.assertFalse(sink.fail_closed)
                self.assertEqual(sink.snapshot()['coalesced'], 1)
                self.assertEqual(sink.snapshot()['diagnostic_rejected'], 1)
            finally:
                writer.release.set()
                self.assertTrue(sink.stop(timeout=1))
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            self.assertEqual(rows[1]['payload'], {'price': [2]})
            self.assertEqual(rows[1]['coalesced_count'], 1)
            self.assertEqual(rows[1]['symbol'], 'BTC')

    def test_critical_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            test_critical_capacity_returns_false_and_latches_fail_closed(pathlib.Path(directory))


def sink_type():
    assert importlib.util.find_spec('runtime_support.bounded_event_sink') is not None, 'bounded sink implementation missing'
    return importlib.import_module('runtime_support.bounded_event_sink').BoundedEventSink


class ControlledWriter:
    def __init__(self, path):
        self.file = open(path, 'ab', buffering=0)
        self.entered = threading.Event()
        self.release = threading.Event()
        self.close_count = 0
        self.thread_ids = []

    def append(self, line):
        self.thread_ids.append(threading.get_ident())
        self.entered.set()
        if not self.release.wait(2):
            raise TimeoutError('test writer deadline')
        self.file.write(line)

    def close(self):
        self.close_count += 1
        self.file.close()


def test_critical_capacity_returns_false_and_latches_fail_closed(tmp_path):
    writer = ControlledWriter(tmp_path / 'events.jsonl')
    sink = sink_type()(tmp_path / 'events.jsonl', capacity=1, writer=writer)
    sink.start()
    try:
        assert sink.enqueue('fill', {'id': 1}) is True
        assert writer.entered.wait(1)
        assert sink.enqueue('risk', {'id': 2}) is True
        before = time.monotonic()
        assert sink.enqueue('fill', {'id': 3}) is False
        assert time.monotonic() - before < 0.2
        assert sink.fail_closed is True
        assert sink.snapshot()['critical_rejected'] == 1
    finally:
        writer.release.set()
        assert sink.stop(timeout=1) is True
    assert [json.loads(line)['payload']['id'] for line in (tmp_path / 'events.jsonl').read_text().splitlines()] == [1, 2]
    assert len(set(writer.thread_ids)) == 1
    assert writer.thread_ids[0] != threading.get_ident()
    assert writer.close_count == 1
