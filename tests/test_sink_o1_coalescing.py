"""Quote replacement is indexed; critical FIFO is never scanned."""
from collections import deque
from test_sink_decimal_detachment import BlockingWriter
from runtime_support.bounded_event_sink import BoundedEventSink

class NoScanDeque(deque):
    def __iter__(self):
        raise AssertionError('linear critical-backlog scan')

def test_quote_coalesces_without_traversing_critical_backlog():
    writer=BlockingWriter()
    sink=BoundedEventSink('unused',capacity=2048,writer=writer)
    sink.start()
    try:
        assert sink.enqueue('fill',{})
        assert writer.entered.wait(1)
        for i in range(1000):
            assert sink.enqueue('risk',{'i':i})
        with sink._condition:
            sink._queue=NoScanDeque(sink._queue)
        assert sink.enqueue('quote',{'n':0},symbol='X')
        for i in range(100):
            assert sink.enqueue('quote',{'n':i},symbol='X')
        assert sink.snapshot()['coalesced']==100
        assert len(sink._quote_pending)==1
    finally:
        writer.release.set()
        assert sink.stop(timeout=2)
    assert not sink._quote_pending
    assert len(writer.lines)==1002
