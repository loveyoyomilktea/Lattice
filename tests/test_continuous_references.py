from runtime_support.continuous_references import pin_command_inputs, release_terminal_reference
from types import SimpleNamespace

def test_pin_captures_exact_command_input_only_at_dispatch():
    captured=[]
    sink=SimpleNamespace(enqueue_pinned=lambda *a,**k:(captured.append((a,k)) or 'token'))
    identity={'generation':3,'purpose':'CLOSE','position_id':'p'}
    pin_command_inputs(sink,identity,order_id='o',symbol='A',snapshot={'version':7},admission={'allowed':True})
    assert identity['evidence_reference_token']=='token'
    assert captured[0][0][1]['snapshot']=={'version':7}
    assert captured[0][0][1]['admission']=={'allowed':True}

def test_release_requires_written_and_real_terminal_fence():
    calls=[]
    sink=SimpleNamespace(reference_status=lambda t:{'state':'pending'},
        release_reference=lambda *a,**k:calls.append((a,k)))
    identity={'evidence_reference_token':'t'}
    assert not release_terminal_reference(sink,identity,terminal=True,late_event_fence=True)
    assert calls==[]
    sink.reference_status=lambda t:{'state':'written'}
    assert release_terminal_reference(sink,identity,terminal=True,late_event_fence=True)
    assert len(calls)==1
