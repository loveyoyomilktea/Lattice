from tools.continuous_monitor import host_observation, monitor_observation

def test_monitor_observation_is_read_only_and_no_stop_commands():
    calls=[]
    def reader(path):
        calls.append(str(path))
        return {'complete':True,'members':{'A':{'state':'Active'}},'captured_at_ns':1}
    row=monitor_observation('/tmp/not-real.sock',reader=reader)
    assert calls==['/tmp/not-real.sock']
    assert row['runtime']['complete'] is True
    assert 'free_bytes' in row['host']
    assert row['action']=='OBSERVE_ONLY'

def test_host_observation_uses_kernel_not_account_facts():
    row=host_observation('.')
    assert row['free_bytes']>=0
    assert row['available_memory_bytes']>0
