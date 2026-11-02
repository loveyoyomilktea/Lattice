def test_sweep_reads_native_terminal_and_checkpoint_not_caller_guess():
    from runtime_support.continuous_references import sweep_terminal_references
    from types import SimpleNamespace
    calls=[]
    sink=SimpleNamespace(reference_status=lambda t:{'state':'written'},
        release_reference=lambda *a,**k:calls.append((a,k)))
    ids={'o':{'evidence_reference_token':'t'}}
    sweep_terminal_references(sink,ids,lookup=lambda oid:SimpleNamespace(is_closed=True),
                              completed_ids=set())
    assert calls==[]
    sweep_terminal_references(sink,ids,lookup=lambda oid:SimpleNamespace(is_closed=True),
                              completed_ids={'o'},late_fenced_ids={'o'})
    assert len(calls)==1 and 'evidence_reference_token' not in ids['o']
