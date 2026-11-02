# S1 MMRS bounded leaf — local source evidence only

## Changed source and exact API

Only vendor/market-maker-rs/src/risk/circuit_breaker.rs changed (implementation and in-file tests). No caller, manifests, lockfiles, PyO3, app, native release build, network, or commit.

```rust
pub fn update_equity_v2(&mut self, equity: Decimal, external_cashflow: Decimal,
    timestamp: u64, day_id: u64, flow_id: &str) -> MMResult<CircuitBreakerState>;
pub fn export_state(&self) -> CircuitBreakerSnapshot;
pub fn restore_state(snapshot: CircuitBreakerSnapshot,
    expected_config: &CircuitBreakerConfig) -> MMResult<Self>;
// feature = "serde":
pub fn export_state_json(&self) -> MMResult<String>;
pub fn restore_state_json(json: &str,
    expected_config: &CircuitBreakerConfig) -> MMResult<Self>;
```

Types are public inside the existing private risk module. Rust callers can infer the returned snapshot type and inspect its public fields; serde JSON methods avoid requiring edits to risk/mod.rs reexports. Parent may reexport the types separately if named imports are desired. JSON functions require the preexisting `serde` feature; this leaf does not enable it for any caller.

## Contract / integration requirements

- V1 `update_equity` still rejects nonzero cashflow; V1-selected and V2-selected inputs cannot mix. V2 starts from `CircuitBreaker::new`, first positive equity and ZERO flow, establishing the reference cut. Initial authoritative V1 or trade-only history is not implicitly migrated.
- V2 neutral = previous neutral + (reported equity - previous reported equity - signed external cashflow). Checked subtraction/addition precedes all state mutation. First neutral = reported equity. Zero/negative reported or neutral equity, overflow, bad cuts fail closed with Manual only if Active; prior halt/cooldown/accounting is preserved.
- Snapshot `current_equity`, `peak_equity`, `equity_history[*].equity` are NEUTRAL under V2. Snapshot `v2.reported_equity` is the last actual reported account equity. `v2.external_cashflow`, `timestamp`, `day_id`, `flow_id`, `day_start_equity` retain the accepted cut and day basis. Snapshot also includes full config, state (halt reason/time or resume_at), daily loss, streaks, volatility, authoritative mode, schema and policy versions.
- `flow_id` is nonempty identity of the COMPLETE net-flow interval, not an individual income row. Same timestamp rows MUST be aggregated upstream. Exact `(reported equity, flow, timestamp, day_id, flow_id)` replay is idempotent; same-time conflict, timestamp/day regression, and immediate interval-ID reuse at a later timestamp reject. The upstream income owner must dedupe historical income IDs, establish interval completeness, bind account/environment/numeraire and provide trusted day ID. This owner does not invent a second cashflow ledger.
- V2 daily loss = max(day_start_neutral - current_neutral, 0), so wins offset losses. V2 trade callback maintains streak only, not duplicate daily equity loss. V1 cumulative losing-trade semantics remain unchanged.
- A strictly larger externally trusted `day_id` sets baseline to the PRIOR accepted neutral (thus the transition observation's loss is counted), clears the daily streak and recomputes daily loss. No UTC/local-clock inference. Halt/cooldown, rolling window and all-time peak remain. Inter-day/gap PnL is conservatively charged to the newly observed day; this leaf cannot infer exact midnight valuation without a trustworthy boundary cut.
- Legacy `reset` is rejected failclosed once V2 is selected, preserving the series and existing halt. No automatic Active reset on day/equity updates. Existing explicit cooldown lifecycle API remains; cooldown timestamp overflow now preserves the halt instead of panicking/wrapping.
- Snapshot schema 2 requires exact policy tag consistent with mode (`MMRS_CASHFLOW_NEUTRAL_V2` or `MMRS_LEGACY_V1`) and exact expected config. Structural restore validates config, accounting consistency, history ordering/window, positive V2 series/cursor, peak/current/history consistency and rejects Active snapshots already breaching triggers. Errors return no owner. V1 snapshots stay V1; outer V2-only consumers MUST require the V2 policy tag, not silently use V1 as V2.
- Snapshot validation is NOT cryptographic authentication: a consistently rewritten state can satisfy invariants. Parent must authenticate/bind persisted state and verify policy/account/environment/source cut; NEVER fallback to a fresh Active owner on restore failure. A valid restored Active state is allowed only when its recorded state and triggers permit it.
- No WS margin completeness/READY policy changes, no inference of authoritative margin fields from balance updates, no production financing proof, and no automatic caller upgrade.

## Real TDD and regression output

All runs offline/locked, existing root target, one build job, debug symbols disabled:

`CARGO_TARGET_DIR=/root/lattice-native-integration/target CARGO_BUILD_JOBS=1 CARGO_PROFILE_DEV_DEBUG=0 cargo test --offline --locked --manifest-path vendor/market-maker-rs/Cargo.toml [--features serde] --lib <filter>`

- 01-red.log: exit 101, missing V2 method (feature-absence compilation RED).
- 02-green.log: exit 0, first deposit/withdrawal/exact replay tracer.
- 03-red.log: exit 101, actual assertion failures for trade double-counting and reset clearing V2 halt.
- 04-green.log: exit 0, accounting/reset tracers fixed.
- 05-red.log: exit 101, missing export/restore API (feature-absence compilation RED).
- 06-green.log: exit 0, full snapshot/cooldown replay/policy/config/tamper tracer.
- 07-red.log: exit 101; eight boundary tests passed, cooldown overflow actually panicked (expected regression RED).
- 08-green-serde.log: exit 0, filtered breaker suite 43 passed, 0 failed.
- 09-green-default.log: exit 0, filtered breaker suite 41 passed, 0 failed.

Coverage includes deposits/withdrawals not PnL, deposit plus genuine loss, replay identity conflict, V1 mode isolation, actual/neutral exhaustion, zero/negative values, decimal overflow, atomic failed day transition, day regression, rollover keeping halt/cooldown/peak/window, full snapshot roundtrip/replay, schema/policy/config/current/peak/daily/Active tamper, JSON missing/unknown/history tamper, cooldown overflow and existing V1 regression tests.

`rustfmt --edition 2024` and vendor `git diff --check` passed. No Cargo.lock changes. Target increased from 1.7G to 2.1G; free disk 5.6G after runs. The edit tool's generic Rust lint initially used an older edition and reported the preexisting Rust-2024 let-chain; actual edition-2024 cargo compilation passed.

## Limits

This is SOURCE_LOCAL_VALIDATED only. B1 native load, caller wiring, authenticated persistence, trusted time/day calibration, complete upstream income/margin facts, restart identity policy, real Production nonzero flow and all Q1/Q2 receipts remain parent-owned/unverified. No Production PASS claimed.
