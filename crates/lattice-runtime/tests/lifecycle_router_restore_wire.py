"""Exercise the real PyO3 router; pass a built extension path as argv[1]."""
import importlib.util
import json
import pathlib
import sys

spec = importlib.util.spec_from_file_location("lattice_py", pathlib.Path(sys.argv[1]))
assert spec is not None and spec.loader is not None
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
router = native.CanonicalLifecycleRouter([("A", "I"), ("B", "J")], "S")
router.register_cycle("A", "old", "ENTRY", 9)
router.retire_instrument("A")
router.register_instrument("A", "I", 2)
router.register_cycle("A", "current", "ASK_ENTRY", 11)
router.register_cycle("B", "removed", "BID_ENTRY", 12)
router.retire_instrument("B")
assert hasattr(native.CanonicalLifecycleRouter, "from_snapshot"), "native router restore API absent"
snapshot = router.snapshot()
assert set(snapshot) == {"schema_version", "strategy_id", "instruments", "orders", "terminal", "account_block", "active_symbols", "epochs", "order_epochs", "cycles", "recovery_required"}
assert snapshot["cycles"] == {"old": 9, "current": 11, "removed": 12}
assert snapshot["order_epochs"] == {"old": 1, "current": 2, "removed": 1}
assert isinstance(snapshot["orders"]["old"], tuple)
wire_snapshot = json.loads(json.dumps(snapshot))
assert isinstance(wire_snapshot["orders"]["old"], list)
assert wire_snapshot["orders"]["old"] == ["A", "ENTRY"]
# Both direct native snapshots and their JSON representation remain restorable.
assert native.CanonicalLifecycleRouter.from_snapshot(snapshot).route_identity("I", "old", "S") == ("A", "ENTRY", 9, 1)
restored = native.CanonicalLifecycleRouter.from_snapshot(wire_snapshot)
assert restored.snapshot() == dict(snapshot, recovery_required=True)
assert not restored.entry_allowed("A")
assert restored.route_identity("I", "old", "S") == ("A", "ENTRY", 9, 1)
assert restored.route_identity("J", "removed", "S") == ("B", "BID_ENTRY", 12, 1)
try:
    restored.allow_recovery(False)
except ValueError:
    pass
else:
    raise AssertionError("recovery authorization bypassed")
restored.allow_recovery(True)
assert restored.entry_allowed("A") and not restored.entry_allowed("B")
try:
    restored.finish_epoch("A", 1)
except ValueError:
    pass
else:
    raise AssertionError("old epoch completed current membership")
assert restored.entry_allowed("A")
for field in snapshot:
    malformed = dict(snapshot)
    del malformed[field]
    try:
        native.CanonicalLifecycleRouter.from_snapshot(malformed)
    except (ValueError, TypeError):
        pass
    else:
        raise AssertionError(f"missing {field} accepted")
for malformed in [dict(snapshot, cycles={}), dict(snapshot, order_epochs={}), dict(snapshot, schema_version=2)]:
    try:
        native.CanonicalLifecycleRouter.from_snapshot(malformed)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid snapshot accepted")
for identity in [[], ["A"], ["A", "ENTRY", "extra"], ["A", 1], "AE"]:
    malformed = dict(wire_snapshot, orders=dict(wire_snapshot["orders"], old=identity))
    try:
        native.CanonicalLifecycleRouter.from_snapshot(malformed)
    except (ValueError, TypeError):
        pass
    else:
        raise AssertionError(f"invalid order identity accepted: {identity!r}")
print("PyO3 router snapshot restore: PASS")
