import importlib.util
import pathlib
import sys

spec = importlib.util.spec_from_file_location('lattice_py', pathlib.Path(sys.argv[1]))
assert spec is not None and spec.loader is not None
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
owner = m.RuntimeUniverse(['A', 'P', 'D', 'R'])
owner.pause('P')
owner.begin_drain('D')
owner.begin_drain('R')
owner.remove_observed('R', 0, 0)
owner.add_cold('W')
owner.set_warming('W')
snapshot = owner.snapshot()
assert len(snapshot['members']) == 5
restored = m.RuntimeUniverse.from_snapshot(snapshot)
assert restored.member_state('A') == 'Recovery'
assert restored.member_state('W') == 'Recovery'
assert restored.member_state('P') == 'Paused'
assert restored.member_state('D') == 'Draining'
assert restored.member_state('R') == 'Removed'
assert all(not restored.admitted(s) for s in ['A', 'P', 'D', 'R', 'W'])
assert restored.universe_version() == owner.universe_version()
for malformed in [dict(snapshot, schema_version=2), dict(snapshot, members=snapshot['members'] + [snapshot['members'][0]])]:
    try:
        m.RuntimeUniverse.from_snapshot(malformed)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid snapshot accepted')
try:
    owner.restore(snapshot)
except ValueError:
    pass
else:
    raise AssertionError('nonfresh owner accepted')
print('PyO3 recovery wire: PASS (snapshot, factory, state/admission, malformed inputs, nonfresh owner)')
