# S1 non-atomic income semantics — engineering proposal, NOT user approval

## Verified source facts

Read-only inspection of NT Binance Futures `crates/adapters/binance/src/futures/execution.rs:1270-1355` shows sequential account/history requests and publication of:

- `observation_kind = NATIVE_BOUNDED_INCLUSIVE_INTERVAL_RESPONSE`
- `atomic_snapshot = false`
- `no_inflight_proof = false`
- `no_late_arrivals_proof = false`
- independent `response_complete`, explicit interval, capacity, request spans and clocks.

A fully paginated response proves bounded response coverage, not remote atomicity, a simultaneous account/income cut, absence of pending transfers, or permanent absence of later-published income. Equal endpoint observations do not repair that logical gap. No producer field is changed and no false flag is synthesized into true.

## Implemented safe distinction

The existing adapter protection owner accepts original `IncomeEvidenceFacts` as observation and returns `OBSERVED_NONATOMIC` unless **all three** guarantee assertions are true. Missing response completeness is rejected. `ATOMIC` is only the classification of the supplied assertions, not authentication of those assertions. A caller must retain the original producer provenance; booleans alone cannot establish venue authority.

`OBSERVED_NONATOMIC` does **not** advance accounting/checkpoint/report watermarks and conservatively halts the existing CircuitBreaker. No extra ledger, mirrored breaker, or resume path is added. An eventual atomic-class assertion cannot clear an existing halt. Legacy complete-cut component APIs retain their existing explicit caller-proof requirements; they must not be fed `response_complete` as a substitute for an atomic/account-cut guarantee. Python now wires the owner APIs; it owns no policy state.

## Decision escalated to parent

Allowing non-atomic response coverage to advance authoritative cashflow-neutral accounting or enable normal maker admission is a material weakening of S1. It is **not approved here** and this document is not user authorization. Parent must explicitly decide the acceptable weaker contract, late-arrival reconciliation, in-flight flow uncertainty and operational failure/recovery policy before canonical caller integration can use these facts as admission evidence. Current S1 remains blocked on that decision and producer/caller integration; this slice does not claim READY.

## Local evidence and boundaries

`cargo test -p lattice-adapter --lib protection_owner` exercises the real adapter-owned MMRS CircuitBreaker with complete/missing/late/replayed income, deposits/withdrawals/funding/real loss, UTC rollover and non-atomic flag combinations. RED was observed before introducing the native owner and before adding fact classification; subsequent owner tests are GREEN. This is offline code evidence, not venue or runtime acceptance.

No NT vendor changes/rebuild, production extension build/install, app/shared-library changes, Sandbox/Production session or commit were performed in this slice. `cargo check -p lattice-py` is type-check-only; it does not build/install a production extension.
