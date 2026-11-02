"""Desired reference pin/release invariants against bounded real sinks."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from runtime_support.bounded_event_sink import BoundedEventSink
from runtime_support import continuous_references as references


def make_sink(tmp_path, **kwargs):
    return BoundedEventSink(tmp_path / 'events', capacity=256,
        segment_policy='ROLLING_RECENT', max_files=3,
        max_file_bytes=1024 * 1024, max_active_references=120, **kwargs)


def wait_for(predicate):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.005)
    assert predicate()


def slots(view):
    return SimpleNamespace(desired_reference_view=lambda symbol, side, level: view[0])


def _reference_released(sink, token):
    try:
        sink.reference_status(token)
    except KeyError:
        return True
    return False


def test_desired_pin_captures_actual_admission_before_native_activation(tmp_path):
    sink = make_sink(tmp_path)
    snapshot = {'version': 7, 'features': [1, 2]}
    admission = {'portfolio_batch': {'decisions': [{'slot': 'A:BUY:0', 'quantity': '2'}]},
                 'venue': {'admitted': True, 'quantity': '2'}}
    with sink._condition:
        sink.start()
        token = references.pin_desired_inputs(sink, symbol='A', side='BUY', level=0,
            generation=3, snapshot=snapshot, admission=admission)
        assert sink.reference_status(token)['state'] == 'pending'
        assert sink.reference_status(token)['reference_identity'] == ('desired', 'A', 'BUY', 0, 3)
        snapshot['features'][0] = 99
        admission['venue']['admitted'] = False
    assert sink.stop(timeout=3)
    status = sink.reference_status(token)
    data = Path(status['segment_path']).read_bytes()
    payload = json.loads(data[status['offset']:status['offset'] + status['length']])['payload']
    assert payload['event'] == 'desired_generation_inputs'
    assert payload['snapshot'] == {'version': 7, 'features': [1, 2]}
    assert payload['admission']['venue']['admitted'] is True
    assert payload['admission']['portfolio_batch']['decisions'][0]['quantity'] == '2'


def test_native_replacement_releases_only_desired_pin_not_order_pin(tmp_path):
    sink = make_sink(tmp_path)
    sink.start()
    desired_token = references.pin_desired_inputs(sink, symbol='A', side='BUY', level=0,
        generation=3, snapshot={'version': 7}, admission={'actual': 'native'})
    order_token = sink.enqueue_pinned('lifecycle', {'event': 'command'}, reference_id='order-1')
    assert desired_token is not None and order_token is not None
    native_slots = slots(((4, 102, 8),))
    assert references.release_retired_desired_pin(sink, desired_token, native_slots,
        symbol='A', side='BUY', level=0)
    assert sink.reference_status(desired_token)['reference_identity'] == ('desired', 'A', 'BUY', 0, 3)
    wait_for(lambda: _reference_released(sink, desired_token))
    assert sink.reference_status(order_token)['state'] in {'pending', 'written'}
    assert sink.stop(timeout=3)
    assert sink.reference_status(order_token)['state'] == 'written'


def test_same_native_generation_is_not_retired_and_withdrawal_is(tmp_path):
    sink = make_sink(tmp_path)
    sink.start()
    token = references.pin_desired_inputs(sink, symbol='A', side='SELL', level=2,
        generation=7, snapshot={}, admission={'decision': 'exact'})
    same = slots(((7, None, None),))
    assert not references.release_retired_desired_pin(sink, token, same,
        symbol='A', side='SELL', level=2)
    assert sink.reference_status(token)['state'] in {'pending', 'written'}
    withdrawn = slots(((8, None, None),))
    assert references.release_retired_desired_pin(sink, token, withdrawn,
        symbol='A', side='SELL', level=2)
    wait_for(lambda: _reference_released(sink, token))
    assert sink.stop(timeout=3)


def test_queued_retired_desired_pin_remains_until_record_written(tmp_path):
    sink = make_sink(tmp_path)
    with sink._condition:
        sink.start()
        token = references.pin_desired_inputs(sink, symbol='A', side='BUY', level=0,
            generation=3, snapshot={'version': 7}, admission={'actual': 'native'})
        assert references.release_retired_desired_pin(sink, token, slots(((4, None, None),)),
            symbol='A', side='BUY', level=0)
        # Marking retirement cannot drop the queued pin before the writer records it.
        assert sink.reference_status(token)['state'] == 'pending'
        assert sink.reference_status(token)['reference_identity'] == ('desired', 'A', 'BUY', 0, 3)
    assert sink.stop(timeout=3)
    with pytest.raises(KeyError):
        sink.reference_status(token)
    assert sink.snapshot()['written'] == 1
    assert sink.worker_error is None


def test_unknown_native_view_or_order_pin_never_releases(tmp_path):
    sink = make_sink(tmp_path)
    sink.start()
    token = references.pin_desired_inputs(sink, symbol='A', side='BUY', level=0,
        generation=3, snapshot={}, admission={})
    assert not references.release_retired_desired_pin(sink, token, slots((None,)),
        symbol='A', side='BUY', level=0)
    assert not references.release_retired_desired_pin(sink, token,
        SimpleNamespace(), symbol='A', side='BUY', level=0)
    order = sink.enqueue_pinned('lifecycle', {}, reference_id='order')
    assert not references.release_retired_desired_pin(sink, order, slots(((4, None, None),)),
        symbol='A', side='BUY', level=0)
    assert sink.stop(timeout=3)
    assert sink.reference_status(token)['state'] == 'written'
    assert sink.reference_status(order)['state'] == 'written'


def test_desired_reference_cap_is_bounded_at_120(tmp_path):
    sink = make_sink(tmp_path)
    with sink._condition:
        sink.start()
        tokens = [references.pin_desired_inputs(sink, symbol='A', side='BUY', level=i,
            generation=1, snapshot={}, admission={}) for i in range(120)]
        assert all(token is not None for token in tokens)
    token = references.pin_desired_inputs(sink, symbol='A', side='BUY', level=120,
        generation=1, snapshot={}, admission={})
    assert token is None
    assert len(sink._references) == 120
    assert sink.snapshot()['accepted'] == 120
    assert sink.stop(timeout=3)
    assert sink.worker_error is None
