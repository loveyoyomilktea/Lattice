# S1 clock wire — source leaf handoff (NOT GREEN)

## Scope and ownership

Only added `crates/lattice-py/src/exchange_clock.rs` and
`tests/test_exchange_clock_binding.py`, plus this evidence directory.
No app/lib.rs edits, cargo commands, native builds, network calls or commits.
The native adapter remains the only semantic owner. The binding performs exact
integer/dictionary shape conversion, calls Rust, and serializes its actual enum
and estimate fields. No policy defaults, timing formula or day calculation live
in Python. No calibration/authenticity claim. UTC day high-water persistence
across restart remains an owner recovery requirement, not solved by this leaf.

## Parent integration required

Add to `crates/lattice-py/src/lib.rs`:

```rust
mod exchange_clock;
```

Inside the existing `#[pymodule]` initializer:

```rust
exchange_clock::register(m)?;
```

Use the initializer's actual module variable in place of `m` if different.
`register` exports class `ExchangeClockV1` and alias `ExchangeClock` (same type).
Parent owns cargo check/B1/build/artifact refresh and actual caller wiring.

## Wire contract

- `ExchangeClockV1(epoch: exact int/u64, cut_id: exact int/u64, policy: dict)`.
- All five native Policy fields required, with exact native names and unsigned
  ranges (`max_drift_ppm` is u32; other policy fields u64).
- `observe(dict)` requires exactly the seven Observation fields from Rust.
  Wall/server times use i64; epoch/cut/monotonic times use u64.
- bool, float, string and custom coercion are rejected; no implicit conversion.
- Unknown/missing fields reject before native mutation. Range errors are PyO3
  integer extraction errors. Native observe errors retain Rust clearing behavior.
- Constructor native error becomes ValueError with actual Rust variant name.
- Observe returns `{version, accepted, reason}`; reason is the actual Rust
  NotReady debug variant or None.
- `estimate(epoch, cut_id, now_mono_ms)` returns `{version, ready, reason}` plus
  on native Ok exactly `lower_ms`, `upper_ms`, `offset_lower_ms`,
  `offset_upper_ms`, `age_ms`, `day_id`. No invented estimate on Err.

## Evidence and verification

1. `red.log`: pre-implementation unittest failed on **MISSING_EXPORT** in actual
   loaded `/root/lattice-native-integration/target/release/lattice_py.so`.
2. `rustfmt.log`: `rustfmt --edition 2021 --check
   crates/lattice-py/src/exchange_clock.rs`, exit 0 (no cargo/build).
3. `loaded-before-parent-build.log`: all 10 tests remain RED on stale artifact,
   expected until parent integration/build. This is not a binding runtime pass.
4. `not-loaded.log`: negative loader test pointed ARTIFACT at an intentionally
   absent path; all 10 skipped with **NOT_LOADED**. Skips are not acceptance PASS.
5. Python AST parse succeeded; 10 test methods collected by unittest.

Initial pytest attempt was blocked: project .venv has no pytest. Replaced tests
with stdlib unittest rather than installing anything; pytest can also collect
these unittest tests if available in the parent environment.

Parent loaded acceptance command (after B1 artifact refresh):

```sh
.venv/bin/python -m unittest tests.test_exchange_clock_binding -v
```

Covered native outputs: MissingSample, IdentityMismatch, InvalidObservation,
Overflow, MonotonicRegression, Stale, CrossDay, UncertaintyExceeded, DayRollback,
InvalidPolicy; exact estimate/offset field fixture; strict wire/missing/extra
fields and parse atomicity. Fixtures are synthetic code-quality evidence only.
No cargo type-check or loaded GREEN is claimed by this leaf.
