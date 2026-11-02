"""Admission detaches domain values before the real worker can observe them."""
import json
import pathlib
import tempfile
import threading
import unittest
from decimal import Decimal
from unittest import mock

from runtime_support.bounded_event_sink import BoundedEventSink


class DomainValue:
    def __init__(self, text):
        self.text = text

    def __str__(self):
        return self.text


class BrokenString:
    def __str__(self):
        raise TypeError('FORBIDDEN_TEST_VALUE')


class BlockingWriter:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.lines = []
        self.thread_ids = []

    def append(self, line):
        self.thread_ids.append(threading.get_ident())
        self.entered.set()
        if not self.release.wait(2):
            raise TimeoutError('test writer deadline')
        self.lines.append(line)

    def close(self):
        pass


class DecimalDetachmentTests(unittest.TestCase):
    def test_normal_admission_encodes_once_and_never_decodes(self):
        writer = BlockingWriter()
        writer.release.set()
        sink = BoundedEventSink('unused', capacity=1, writer=writer)
        original_dumps = json.dumps
        with mock.patch('runtime_support.bounded_event_sink.json.loads',
                        side_effect=AssertionError('unexpected JSON round trip')), \
                mock.patch('runtime_support.bounded_event_sink.json.dumps', wraps=original_dumps) as dumps:
            sink.start()
            try:
                self.assertTrue(sink.enqueue('risk', {'price': Decimal('1.00')}))
            finally:
                self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(dumps.call_count, 1)
        self.assertIsNone(sink.worker_error)
        self.assertEqual(json.loads(writer.lines[0])['payload'], {'price': '1.00'})

    def test_coalescing_count_growth_cannot_exceed_event_limit(self):
        writer = BlockingWriter()
        payload = {'price': Decimal('1')}
        limit = len((json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': 'quote',
                                 'symbol': 'BTC', 'payload': payload, 'coalesced_count': 0},
                                default=str) + '\n').encode())
        sink = BoundedEventSink('unused', capacity=1, writer=writer, max_event_bytes=limit)
        sink.start()
        try:
            self.assertTrue(sink.enqueue('fill', {}))
            self.assertTrue(writer.entered.wait(1))
            for _ in range(10):
                self.assertTrue(sink.enqueue('quote', payload, symbol='BTC'))
            with self.assertRaises(ValueError):
                sink.enqueue('quote', payload, symbol='BTC')
            self.assertEqual(sink.snapshot()['coalesced'], 9)
            self.assertEqual(sink.snapshot()['invalid_rejected'], 1)
            self.assertFalse(sink.fail_closed)
        finally:
            writer.release.set()
            self.assertTrue(sink.stop(timeout=1))
        self.assertEqual(json.loads(writer.lines[1])['coalesced_count'], 9)
        self.assertTrue(all(len(line) <= limit for line in writer.lines))

    def test_domain_values_detach_before_worker_serialization(self):
        writer = BlockingWriter()
        sink = BoundedEventSink('unused', capacity=2, writer=writer)
        sink.start()
        try:
            self.assertTrue(sink.enqueue('fill', {}))
            self.assertTrue(writer.entered.wait(1))
            domain = DomainValue('domain-before')
            payload = {'nested': [{'price': Decimal('1.2300'), 'domain': domain}],
                       'tuple': (Decimal('-0.00'), None, True), 'unicode': '价格'}
            expected = json.loads(json.dumps(payload, default=str, allow_nan=False))
            self.assertTrue(sink.enqueue('risk', payload))
            domain.text = 'domain-after'
            payload['nested'][0]['price'] = Decimal('999')
            payload['tuple'] = ()
        finally:
            writer.release.set()
            self.assertTrue(sink.stop(timeout=1))
        self.assertEqual(json.loads(writer.lines[1])['payload'], expected)
        self.assertTrue(all(t != threading.get_ident() for t in writer.thread_ids))
        self.assertIsNone(sink.worker_error)
        self.assertFalse(sink.fail_closed)

    def test_invalid_values_and_credentials_stay_sanitized(self):
        payloads = [
            {'x': float('nan')}, {'x': float('inf')}, {'x': -float('inf')},
            {'x': Decimal('NaN')}, {'x': Decimal('Infinity')},
            {'x': Decimal('sNaN')}, {'x': BrokenString()},
            {'nested': [{'API-Key': 'FORBIDDEN_TEST_VALUE'}]},
            {1: 'invalid key'},
        ]
        cycle = []
        cycle.append(cycle)
        payloads.append({'x': cycle})
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / 'events.jsonl'
            sink = BoundedEventSink(path, capacity=2)
            sink.start()
            try:
                for payload in payloads:
                    with self.subTest(payload_type=type(payload['x']) if 'x' in payload else dict):
                        with self.assertRaises(ValueError) as raised:
                            sink.enqueue('risk', payload)
                        self.assertNotIn('FORBIDDEN_TEST_VALUE', str(raised.exception))
                self.assertTrue(sink.fail_closed)
                self.assertEqual(sink.snapshot()['invalid_rejected'], len(payloads))
            finally:
                self.assertTrue(sink.stop(timeout=1))
            self.assertEqual(path.read_bytes(), b'')

    def test_default_str_expansion_obeys_exact_event_byte_limit(self):
        payload = {'price': Decimal('1.2300'), 'domain': DomainValue('价格')}
        row = (json.dumps({'contract': 'OBSERVATION_QUEUE_V1', 'kind': 'risk',
                           'symbol': None, 'payload': payload, 'coalesced_count': 0},
                          default=str, allow_nan=False) + '\n').encode()
        for limit, accepted in ((len(row), True), (len(row) - 1, False)):
            with self.subTest(limit=limit):
                writer = BlockingWriter()
                writer.release.set()
                sink = BoundedEventSink('unused', capacity=1, writer=writer,
                                        max_event_bytes=limit)
                sink.start()
                try:
                    if accepted:
                        self.assertTrue(sink.enqueue('risk', payload))
                    else:
                        with self.assertRaises(ValueError):
                            sink.enqueue('risk', payload)
                        self.assertTrue(sink.fail_closed)
                finally:
                    self.assertTrue(sink.stop(timeout=1))
                self.assertEqual(writer.lines, [row] if accepted else [])
