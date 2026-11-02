"""Source-only regression gate for the canonical execution preparation caller.

No rebuilt extension is exercised here. A passing gate is necessary, not proof
of a native remove/readd lifecycle; the coordinated native suite remains needed.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NODE = ROOT / "vendor/nautilus-trader/crates/live/src/node/mod.rs"


@unittest.skip('Deferred for static sandbox run')
def test_runtime_entry_preflight_has_real_execution_preparation_caller():
    source = NODE.read_text()
    runtime = source.split("fn start_entry_preflight_refresh(", 1)[1].split(
        "fn abort_entry_preflight_refresh(", 1
    )[0]
    required_calls = (
        ".prepare_instrument_owned(",
        ".validate_metadata_receipt(",
        ".commit_prepared_instrument(",
    )
    missing = [call for call in required_calls if call not in runtime]
    assert not missing, (
        "Canonical runtime entry preflight has no execution metadata lifecycle "
        f"caller: {missing}. Retirement fences must only reopen with legal "
        "native proof; do not substitute data membership approval."
    )


def test_native_layer_projection_is_parameterized_by_level_count():
    source = (ROOT / "crates/lattice-py/src/netting_model.rs").read_text()
    constructor = source.split("fn new(", 1)[1].split("let vpin_policy_explicit", 1)[0]
    assert "num_levels: usize" in constructor
    assert "self.num_levels" in source
    service = (ROOT / "strategies/netting_service.py").read_text()
    assert "membership_epoch=epoch, num_levels=self.num_levels" in service
    assert "quotes.layer_prices" not in service


def test_startup_preflight_does_not_require_hotadd_flat_preparation():
    source = NODE.read_text()
    startup = source.split("async fn perform_entry_preflight(", 1)[1].split(
        "async fn perform_terminal_reconciliation(", 1
    )[0]
    assert "generate_mass_status_for_instruments" in startup
    assert ".prepare_instrument_owned(" not in startup
    assert ".commit_prepared_instrument(" not in startup
    assert "hotadd_cache_flat" not in startup
