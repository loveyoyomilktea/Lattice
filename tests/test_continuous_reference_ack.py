from runtime_support.continuous_references import release_acknowledged_references

def test_only_exact_native_ack_ids_release_decision_pins_after_memory_purge():
    from types import SimpleNamespace
    released=[]
    sink=SimpleNamespace(reference_status=lambda t:{'state':'written'},
                         release_reference=lambda *a,**kw:released.append((a,kw)))
    ids={'a':{'evidence_reference_token':'a-token'},'b':{'evidence_reference_token':'b-token'}}
    release_acknowledged_references(sink,ids,acknowledged_order_ids=['a'])
    assert len(released)==1
    assert 'evidence_reference_token' not in ids['a']
    assert ids['b']['evidence_reference_token']=='b-token'
