# S2 fill admission — SOURCE_LOCAL_VALIDATED

## Owned changes and exact interface

Confirmed actual source paths before editing:
- `crates/lattice-adapter/src/maker_economics.rs`
- `crates/lattice-adapter/tests/maker_economics.rs`
- `crates/lattice-py/src/maker_economics.rs`

```rust
// lattice_adapter::maker_economics; no shared lib.rs reexport required
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FillAdmissionStatus { Accepted, Duplicate }
pub fn record_fill_v2(&mut self, fill: NativeFillEvidence)
    -> Result<FillAdmissionStatus, EconomicsError>;
// unchanged signature, delegates to v2 and maps either success to ()
pub fn record_fill(&mut self, fill: NativeFillEvidence)
    -> Result<(), EconomicsError>;
```

Python `MakerEconomicsLedger.observe_native_fill(evidence: dict[str, str]) -> bool`:
- `True` = Accepted; first successful native-owner write.
- `False` = Duplicate; exact replay, no accounting or capacity mutation.
- `ValueError` retains original validation, DuplicateConflict, CapacityExceeded errors.
- Existing `observe_fill(evidence)` and `observe_fill_quote(evidence, quote)` still return `None`; both use the same admission path. Do not call either legacy method before the new method for an event intended for SIM, since the new method would then correctly return False.
- Evidence schema is exactly the existing observe_fill schema: required native_order_id, native_trade_id, symbol, side (BUY/SELL), fill_price, fill_quantity, commission, commission_currency, maker (true/false), fill_event_ns, fill_local_ns. Optional midpoint_event, midpoint_event_ns, midpoint_local, midpoint_local_ns, close_pnl. All values strings; omit unavailable optional values.

Only the existing MakerEconomics fills/fill_keys owner handles identity `(native_order_id, native_trade_id)`. No second identity map or ledger. Original validate/compare/capacity/checked accounting order retained. Valid conflicting payloads return DuplicateConflict even when full; exact replay succeeds when full; new keys return CapacityExceeded without mutation. Invalid payload validation still precedes replay classification, as before.

## Actual RED / GREEN evidence

Every cargo invocation used the original root target (default `target/debug`), `--offline -j 1`, `CARGO_BUILD_JOBS=1`, and `CARGO_INCREMENTAL=0`; no release, network, commit, manifests, or lockfile edits.

1. `01-owner-red.log`: `cargo test --offline -j 1 -p lattice-adapter --test maker_economics fill_admission_reports_acceptance_and_replay_across_legacy_api`, exit 101. Actual missing enum/method compiler failures before owner implementation.
2. `02-owner-green.log`: `cargo test --offline -j 1 -p lattice-adapter --test maker_economics`, exit 0, 23 passed.
3. `03-py-red-build.log`: `cargo build --offline -j 1 -p lattice-py`, exit 0. Built debug extension before binding implementation.
4. `04-py-red.log`: `python3 evidence/construction/S2/fill-admission/check_native_fill.py`, exit 1. Actual AttributeError for absent observe_native_fill on freshly built debug extension.
5. `05-py-green-build.log`: same debug build after binding implementation, exit 0.
6. `06-py-green.log`: same real-extension script, exit 0. Verifies strict bool, mixed legacy/v2 replay, conflict, capacity, quote compatibility and unchanged snapshots.
7. `07-adapter-regression.log`: `cargo test --offline -j 1 -p lattice-adapter`, exit 0. Programmatically aggregated 299 passed / 0 failed over 42 suite results (including zero-test unit/doc results); maker_economics 24 passed. Additional characterization test checks all payload fields, both identity halves and full-capacity behavior without changing implementation.

`git diff --check` passed. Builds report preexisting vendor unused import/variable and test dead-code warnings; no vendor edits made. Runtime binding evidence uses `target/debug/liblattice_py.so` directly; does not use or modify release artifact. Evidence script can be rerun after the same debug cargo build.

## Parent / B1 boundary

Parent should call the new method once on the authoritative native event evidence and forward to SIM exactly once only when result `is True` (Rust: FillAdmissionStatus::Accepted). False is a successful no-op. Errors must fail closed and retain native evidence externally. Shared bridge/app/NT code was deliberately untouched under exclusive file ownership.

This slice supplies the admission decision, NOT an atomic transaction with SIM. If SIM fails after Accepted, owner replay returns Duplicate: blindly retrying the event cannot safely reissue SIM. Parent/B1 must establish failure handling and a recoverable handoff policy without adding a second identity owner; no exactly-once cross-component crash recovery is claimed. Identity state remains in-memory; restart/durable replay policy is also pending.

The new bool method consumes the existing fully prepared fill evidence schema. Existing quote helper remains None-returning for compatibility. Parent must preserve the original causal midpoint evidence consistently across replays rather than changing payload from a later quote. No native-event-object marshalling or quote-plus-status API was introduced.

Pending B1: active native artifact loading/version verification, real caller wiring to existing SIM bridge, duplicate native callback proving SIM fill_updates/commission/deviation update only once, conflicts/capacity rejection propagation, and failure/restart handling. Local debug native import has passed; deployed/release artifact, NT lifecycle and Production validation have not been performed. Existing vendor dirty state and other agents' untracked app/evidence files predated or arose independently of this slice and were not edited.
