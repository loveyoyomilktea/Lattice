import importlib.util
import sys

spec = importlib.util.spec_from_file_location("lattice_py", sys.argv[1])
assert spec is not None and spec.loader is not None
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

owner = module.RuntimeUniverse(["A"])
epoch = owner.member_epoch("A")
check = owner.admitted_inactive_passive_reduce_only
assert not check("A", epoch, True, True)
owner.pause("A")
assert check("A", epoch, True, True)
assert not owner.admitted("A")
assert not check("A", epoch, False, True)
assert not check("A", epoch, True, False)
assert not check("A", epoch + 1, True, True)
assert not check("missing", epoch, True, True)
owner.begin_drain("A")
assert check("A", epoch, True, True)
owner.remove_observed("A", 0, 0)
assert not check("A", epoch, True, True)
owner.add_cold("A")
owner.begin_drain("A")
assert not check("A", epoch, True, True)
assert check("A", owner.member_epoch("A"), True, True)