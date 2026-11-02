"""Scoped native debug-extension contract; never uses an installed release wheel."""
import importlib.util
import pathlib

path = pathlib.Path(__file__).resolve().parents[1] / "target/debug/liblattice_py.so"
spec = importlib.util.spec_from_file_location("lattice_py", path)
native = importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)


def test_cancel_cause_wire_and_original_context():
    for batch in (False, True):
        slots = native.MakerQuoteSlots(2, 0)
        slots.set_desired("BTC", "BUY", 0, 1, 100, 2)
        slots.commands(10)
        slots.register_issued("BTC", "BUY", 0, 1, "order-1")
        slots.observe("BTC", "BUY", 0, "order-1", "ACKNOWLEDGED")
        slots.set_desired("BTC", "BUY", 0, 2, None, None)
        context = dict(role="OPENING", member_epoch=7, feature_epoch=8,
                       decision_id="decision-2", snapshot_version=9,
                       original_block_reason="RISK_CAPACITY", bbo_bid_ticks=99,
                       bbo_ask_ticks=101, bbo_ns=11, decision_ns=12, quote_age_ns=2)
        slots.record_cancel_context("BTC", "BUY", 0, 2, context)
        command = (slots.commands_batch(20, 1, 100, 1) if batch else slots.commands(20))[0]
        assert command["cancel_cause"] == "DESIRED_WITHDRAWAL"
        expected = dict(schema_version=1, order_id="order-1", cause="DESIRED_WITHDRAWAL",
                        generation=2, submitted_generation=1, command_ns=20,
                        working_price_ticks=100, working_quantity_atoms=2,
                        desired_price_ticks=None, desired_quantity_atoms=None, context=context)
        assert command["cancel_diagnostic"] == expected
        assert slots.cancel_diagnostic("BTC", "BUY", 0, "order-1") == expected
        command["cancel_diagnostic"]["context"]["original_block_reason"] = "MUTATED"
        assert slots.cancel_diagnostic("BTC", "BUY", 0, "order-1") == expected
