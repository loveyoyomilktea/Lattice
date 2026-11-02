# S1 income watermark evidence

Implemented in `crates/lattice-adapter/src/protection_owner.rs` with focused integration coverage in `crates/lattice-adapter/tests/income_interval_v2.rs`.

## API

- `IncomeCheckpoint::query_interval_v2(end_ms: u64, max_rows: usize) -> Result<IncomeIntervalV2, String>` produces version 2 interval contract. It uses persisted `checkpoint.end_ms` as inclusive `start_ms`, so intervals overlap at the watermark across UTC midnight. Capacity is explicit; zero capacity and regressing end are rejected.
- `IncomeCheckpoint::observe_v2(rows, &interval, now_ms, asset) -> Result<(IncomeCheckpoint, Decimal), String>` accepts only V2 intervals that start at the persisted watermark and rejects row/seen capacity exhaustion. On error, no new checkpoint is returned, so caller must not advance persisted state.
- `IncomeCheckpoint::observe` and V1 checkpoint version remain unchanged for compatibility.

This is a native Rust owner API only. It does **not** establish that native HTTP is wired. No PyO3, app, NT, or `lib.rs` changes were made.

## Verification

Strict TDD RED: before the V2 method existed, ran:

`CARGO_BUILD_JOBS=1 CARGO_PROFILE_DEV_DEBUG=0 cargo test -p lattice-adapter --test income_interval_v2`

It failed as expected with `E0599: no method named query_interval_v2`.

GREEN: same command passed (`1 passed`). Existing vendor warnings remain; focused test also has an unused import warning (`RawIncomeRow`). No network, release, or PyO3 build was run.
