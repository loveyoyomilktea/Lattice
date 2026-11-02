"""Source-only freeze gate; native Cargo tests remain reserved for the parent."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
CRATES = ROOT / "vendor/nautilus-trader/crates"


class NativeLeverageOwnerSource(unittest.TestCase):
    def test_adapter_waits_for_original_owner_before_issuing_prepared_receipt(self):
        source = (CRATES / "adapters/binance/src/futures/execution.rs").read_text()
        start = source.index("fn prepare_instrument_owned(")
        source = source[start:]
        ordered = ["hotadd_flat_readback(&symbol, &readback, Some(leverage))",
                   "try_send_account_leverage(leverage_proof.clone())",
                   "acknowledgement.await", "leverage_owner_receipt.proof != leverage_proof",
                   "ExecutionMetadataReceipt::new(binding, instrument", "leverage_owner_receipt,"]
        offsets = [source.index(token) for token in ordered]
        self.assertEqual(offsets, sorted(offsets))
        self.assertNotIn("native account leverage reconciliation required", source)
        adapter = (CRATES / "adapters/binance/src/futures/execution.rs").read_text()
        self.assertIn("issued.leverage_owner_receipt.proof.binding", adapter)
        self.assertIn("10.min(tier.initial_leverage)", adapter)
        proof_check = adapter[adapter.index("fn validate_account_leverage_proof("):adapter.index("fn validate_metadata_receipt(")]
        for check in ["binding.client_id() == self.core.client_id", "binding.account_id() == self.core.account_id", "binding.session_id() == self.retirement_session", "binding.generation() > 0", "binding.generation() > *current", "fence.instrument_generation < binding.generation()"]:
            self.assertIn(check, proof_check)
        cache = (CRATES / "common/src/cache/mod.rs").read_text()
        account_mut = cache[cache.index("pub fn account_mut("):cache.index("pub fn account_owned(")]
        self.assertIn("self.advance_state_generation();", account_mut)

    def test_original_owner_mutation_preserves_read_only_adapter_boundary(self):
        cache = (CRATES / "common/src/cache/mod.rs").read_text()
        view = cache[cache.index("impl CacheView {"):cache.index("impl From<Rc<RefCell<Cache>>>")]
        self.assertNotIn("borrow_mut", view)
        owner = (CRATES / "common/src/messages/account_leverage.rs").read_text()
        self.assertIn(".account_mut(&account_id)", owner)
        self.assertIn("margin.set_leverage(instrument_id, proof.leverage)", owner)
        self.assertNotIn("account_owned", owner.split("#[cfg(test)]")[0])
        self.assertIn("canonical_balance_event_id", owner)
        self.assertIn("sender.is_canceled()", owner)
        engine = (CRATES / "execution/src/engine/mod.rs").read_text()
        self.assertIn("client.validate_account_leverage_proof(proof)", engine)
        self.assertIn("&mut self.cache.borrow_mut(), event, now", engine)
        emitter = (CRATES / "live/src/execution/emitter.rs").read_text()
        self.assertIn("ExecutionEvent::AccountLeverage(event)", emitter)


if __name__ == "__main__":
    unittest.main()
