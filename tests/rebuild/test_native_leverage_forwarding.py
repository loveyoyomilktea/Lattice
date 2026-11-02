from pathlib import Path


def test_live_execution_wrapper_forwards_leverage_proof_to_original_adapter():
    source = Path('vendor/nautilus-trader/crates/live/src/execution/client.rs').read_text()
    assert 'fn validate_account_leverage_proof' in source
    assert 'self.client.borrow().validate_account_leverage_proof(proof)' in source
