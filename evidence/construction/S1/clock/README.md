# S1 exchange clock bounded leaf

## Scope
Only new std-only module `crates/lattice-adapter/src/exchange_clock.rs` and direct-path real-module tests `crates/lattice-adapter/tests/exchange_clock.rs`. No lib.rs registration, PyO3/NT/canonical caller, native server_time acquisition, HTTP owner, network request, cargo, release build or commit was performed. Parent must wire module and caller. This is a pure supplied-fact contract, NOT proof of live integration/sample authenticity.

## Exact API (EXCHANGE_CLOCK_V1)
- `pub const EXCHANGE_CLOCK_VERSION: &str = "EXCHANGE_CLOCK_V1"`
- `ExchangeClock::new(epoch: u64, cut_id: u64, policy: Policy) -> Result<Self, NotReady>`
- `observe(&mut self, observation: Observation) -> Result<(), NotReady>`
- `estimate(&mut self, epoch: u64, cut_id: u64, now_mono_ms: u64) -> Result<Estimate, NotReady>`
- Policy public fields: `max_age_ms: u64`, `max_uncertainty_ms: u64` (FULL interval width), `max_drift_ppm: u32` (0..=1_000_000).
- Observation public fields: `epoch/cut_id: u64`, `request_wall_ms/receive_wall_ms/server_time_ms: i64`, `request_mono_ms/receive_mono_ms: u64`.
- Estimate public fields: `lower_ms/upper_ms/offset_lower_ms/offset_upper_ms/day_id: i64`, `age_ms: u64`.
- NotReady variants: MissingSample, InvalidPolicy, IdentityMismatch, InvalidObservation, MonotonicRegression, Stale, UncertaintyExceeded, CrossDay, DayRollback, Overflow.

## Equations and boundaries
Let S=server_time_ms, Wq/Wr=local wall request/receive, Mq/Mr=local monotonic request/receive, N=read monotonic.
- V1 strictly requires Wr-Wq == Mr-Mq >= 0 (integer-ms equality). Wall steps during the request are rejected. This is intentionally conservative; independently truncated real clocks may differ 1ms and be rejected. Future tolerance requires a widened, versioned contract, not silently relaxing this check.
- Stored observation-time offset bounds: [S-Wr, S-Wq]. These are nominal offsets at observation, NOT offsets against a future wall clock or drift-expanded estimate bounds.
- R=Mr-Mq; A=N-Mr; D=ceil((R+A)*max_drift_ppm/1_000_000).
- Inclusive estimated exchange interval: [S+A-D, S+A+R+D]. All additions/subtractions/products/conversions checked, failure -> Overflow, no wrapping/saturating.
- Freshness uses monotonic receive elapsed ONLY; A <= max_age_ms allowed. Full interval width <= max_uncertainty_ms allowed. Zero limits and zero RTT allowed. Negative server epoch timestamp rejected.
- Ready day is lower.div_euclid(86_400_000) only if upper yields same day. An upper endpoint exactly at midnight is CrossDay. No local-current-wall input is accepted.
- Identity must match on ingestion AND read. Invalid ingestion clears the current sample (fail closed) but preserves day and monotonic high-water marks. Wrong-identity reads do not mutate readiness.
- New request may not precede the latest accepted monotonic read/receive; new receive must strictly exceed that mark, preventing replay and deliberately excluding overlapping request ingestion. Equal monotonic reads allowed. Time-valid failed reads (stale/cross-day/etc.) advance monotonic high-water; successful ready reads alone advance day high-water.
- Any later ready result below the instance's previously returned day -> DayRollback, including after local wall rollback plus replacement observation.
- Epoch/cut fixed for instance lifetime; construct a new instance on identity/monotonic-origin change. No persistence/reset API: parent must preserve day high-water over reconstruction/restart if required. This leaf does not claim restart rollback protection.
- Assumptions: S was genuinely sampled during the request window from intended exchange; S is accurate in declared ms semantics; quantization/error and clock rate assumptions must be justified by the future owner. No authenticity validation or active sample acquisition.

## Real executions
Commands run from `/root/lattice-native-integration`; executable always `/tmp/s1-exchange-clock-tests`, never shared Cargo target.
1. First test written; temporary compiling contract skeleton returned MissingSample. `rustc --edition=2021 --test crates/lattice-adapter/tests/exchange_clock.rs -o /tmp/s1-exchange-clock-tests`; binary failed exit 101 (red1.log); minimal interval implementation passed (green1.log).
2. Added boundary tests before guard implementation; same compile/run -> exit 101, 1 passed / 9 failed (red2.log). Implemented guards/drift/rollback and rustfmt only the two owned files.
3. `rustc --edition=2021 -D warnings --test crates/lattice-adapter/tests/exchange_clock.rs -o /tmp/s1-exchange-clock-tests` followed by binary -> exit 0, 10 passed / 0 failed (green2.log), no compiler warnings (green2-build.log).

TDD granularity note: initial behavior used a vertical RED/GREEN slice; boundary behaviors were added as one RED/GREEN batch, not one separate executable cycle per assertion. No mocked module or fabricated output.

## Minor environment issue
Bare `python` absent; discovery retried successfully with `python3`. Initial write-time formatter checks reported unformatted Rust / missing not-yet-created module; final rustfmt and warning-denied compile passed.
