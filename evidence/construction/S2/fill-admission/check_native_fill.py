"""Exercise the debug PyO3 artifact; no fallback or release artifact."""
import importlib.util
from pathlib import Path

root = Path(__file__).resolve().parents[4]
artifact = root / "target/debug/liblattice_py.so"
spec = importlib.util.spec_from_file_location("lattice_py", artifact)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fill(**changes):
    return dict(dict(native_order_id="o1", native_trade_id="t1", symbol="BTC-USD",
                     side="BUY", fill_price="99", fill_quantity="2", commission="0.10",
                     commission_currency="USD", maker="true", midpoint_event="100",
                     midpoint_local="100", midpoint_event_ns="100", midpoint_local_ns="200",
                     fill_event_ns="110", fill_local_ns="210"), **changes)


ledger = module.MakerEconomicsLedger(2, 10)
assert ledger.observe_native_fill(fill()) is True
before = ledger.snapshot()
assert ledger.observe_native_fill(fill()) is False
assert ledger.observe_fill(fill()) is None
assert ledger.snapshot() == before
# Legacy and V2 share the exact same owner, in either call order.
second = fill(native_order_id="o2")
assert ledger.observe_fill(second) is None
assert ledger.observe_native_fill(second) is False
before = ledger.snapshot()
for evidence, error in [(fill(commission="0.2"), "DuplicateConflict"),
                        (fill(native_order_id="o3"), "CapacityExceeded")]:
    try:
        ledger.observe_native_fill(evidence)
    except ValueError as exc:
        assert error in str(exc), str(exc)
    else:
        raise AssertionError(f"expected {error}")
    assert ledger.snapshot() == before
assert ledger.observe_native_fill(fill()) is False
quote = dict(symbol="BTC-USD", ts_event="100", ts_init="200", bid_price="99", ask_price="101")
assert ledger.observe_fill_quote(fill(), quote) is None
assert ledger.snapshot() == before
print("PASS: debug PyO3 accepted bool, duplicate, conflict, capacity, legacy and quote compatibility")
