# S1 clock ns owner handoff

Implemented only adapter src/exchange_clock.rs and adapter tests/exchange_clock.rs; no PyO3/app edits, network, commit or release. Existing V1 constant, Observation, Policy, observe and estimate preserved; 18 original tests unchanged.

## Exact Rust API for parent PyO3 wire

```rust
use lattice_adapter::exchange_clock::{
    ObservationNs, EXCHANGE_CLOCK_NS_VERSION,
}; // EXCHANGE_CLOCK_NS_VERSION == "EXCHANGE_CLOCK_NS_V2"

self.inner.observe_ns(ObservationNs {
    epoch,                 // u64, exact Python int
    cut_id,                // u64
    request_wall_ns,       // i64, original raw ns
    receive_wall_ns,       // i64, original raw ns
    request_mono_ns,       // u64, original raw ns
    receive_mono_ns,       // u64, original raw ns
    server_time_ms,        // i64, venue ms timestamp, NOT converted to ns
}) // Result<(), NotReady>

self.inner.estimate_ns(epoch, cut_id, now_mono_ns)
// (u64, u64, u64) -> Result<Estimate, NotReady>
```

Suggested Python methods: `observe_ns(observation: exact dict)` with exactly the seven fields above; `estimate_ns(epoch: exact int, cut_id: exact int, now_mono_ns: exact int)`. Reuse existing exact-int checks (reject bool/float/coercible types). Return version EXCHANGE_CLOCK_NS_V2 on these methods, actual Rust reason, accepted/ready, and existing Estimate fields lower_ms, upper_ms, offset_lower_ms, offset_upper_ms, age_ms, day_id. Existing methods retain EXCHANGE_CLOCK_V1. Parent must adapt outcome helper to select version, never round raw ns before delegation. Current PyO3 is intentionally untouched and DOES NOT yet expose these methods.

Policy remains explicit ms fields, no defaults and no hidden +1 server error. Server timestamp quantization/authenticity remains caller-certified via server_time_uncertainty_ms; local ns-to-ms enclosure is performed explicitly by owner.

## Interval construction

With exact ns RTT R, exact ns age A, M=1e6 ns/ms, S=server_time_ms*M, U=server_error_ms*M:

- D=ceil((R+A)*ppm/1e6) ns; receive-only D0=ceil(R*ppm/1e6) ns.
- Native interval [S+A-U-D, S+A+R+U+D]. Return floor(lower/M), ceil(upper/M).
- Receive offset [S-U-D0-receive_wall_ns, S+R+U+D0-receive_wall_ns], also outward rounded, including negative offsets.
- age_ms=ceil(A/M) for conservative evidence; max_age_ms compares exact A to max_age_ms*M.
- Width and inclusive day gates apply to returned ms enclosure (thus conservatively fail closed near midnight).
- i128 intermediate arithmetic covers all typed input ranges; checked final i64 conversion rejects overflow.
- One ExchangeClock owner retains one active version sample. Observation of either version clears both samples first, including on ingestion failure. Mismatched estimate version returns MissingSample. Both versions share day high-water and exact ns monotonic high-water (u128 retains full V1 u64-ms range).

## Real execution evidence

All cargo runs used original repository target, --offline, -j 1, CARGO_INCREMENTAL=0.

- baseline.log: original 18/18 tests pass.
- red1.log: first ns regression fails compilation because ObservationNs/version/methods do not yet exist, before implementation.
- green1.log: first added regression + original 18 pass.
- green2.log: 23/23 pass, including 1,728 request/RTT/age/ppm/server-error combinations against an independent rational ns oracle proving true interval subset of returned ms interval, including negative offsets.
- red2-unsafe-ceil-age.log: mutation restoring ceil(now)-ceil(receive) age makes concrete ns boundary test and rational subset test fail (2 failed). Source restored before final validation. This is mutation evidence, not a second test-first implementation cycle.
- final-cargo.log: `CARGO_INCREMENTAL=0 cargo test --offline -j 1 -p lattice-adapter` passed all suites, including clock 23/23; git diff --check and rustfmt --check passed.

Concrete lost upper bound: request=999999ns, receive=1000001ns, now=2000000ns, server=2000ms, zero drift/error. True upper=2001.000001ms => returned upper=2002ms. Unsafe ceil age subtraction produces upper=2001ms. Other tests cover exact age limit +1ns, width accounting for output quantization, midnight, identity, monotonic replay, shared ms/ns high-water, readiness clearing, day rollback, negative exchange bounds and final i64 overflow.

Only existing vendor orderbook-core warnings were emitted; no changed-file warnings. No blocker; parent PyO3/raw-caller wiring and loaded-extension verification remain explicitly pending.
