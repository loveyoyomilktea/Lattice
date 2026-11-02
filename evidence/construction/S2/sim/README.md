# S2 SIM leaf result — local only

Modified source: `vendor/microstructure-sim/metrics/src/microstructure.rs` only (including six unit tests). No app/Lattice/NT source writes, commit, release, install, network or runtime session performed by this child. Other writers' dirty state was preserved. Parent HEAD changed concurrently during execution; source.json records the actual final observed parent revision, not an assertion that this child committed it.

## Real results

Commands use `cargo test --offline --manifest-path vendor/microstructure-sim/Cargo.toml --target-dir target -j 1 -p metrics-engine`, debug profile. Each command, UTC start/end, independent exit and full output is in numbered JSON/log files; tests.json aggregates actual summaries.

- 01 RED horizon independence: exit 101, 0 passed / 1 failed, failed at 5s `[1,0,0,0] != [1,1,0,0]`; 02 GREEN exit 0.
- 03 RED missing quote: exit 101, 0 passed / 1 failed (NaN was inserted as sample); 04 GREEN exit 0.
- 05 RED pending bound: exit 101, 0 passed / 1 failed (>10000 pending); 06 GREEN exit 0.
- 07 RED snapshot availability/rejection contract: exit 101, 0 passed / 1 failed (absent serialized counts); 08 GREEN exit 0.
- 09 RED retained statistics bound: exit 101, 0 passed / 1 failed (>10000 samples); 10 GREEN exit 0.
- 11 instrument-instance isolation/out-of-order test: exit 0 immediately; no additional production change for existing instance isolation.
- 12 full crate and 13 final crate: exit 0 each; 8 passed / 0 failed / 0 ignored, doc tests 0. Six SIM tests plus two existing performance tests.
- rustfmt check and vendor scoped git diff --check: independent exit 0, recorded in static-checks.json.
- Dependency orderbook-core emitted 8 compiler warnings; original metrics warnings were present in RED logs and removed along with unused recent-fill duplicate storage. No warning suppression.
- Initial discovery command used unavailable bare python (exit 127); rerun with python3 succeeded. Cargo created a previously absent untracked vendor Cargo.lock offline; moved to evidence/generated-sim-Cargo.lock so only the authorized source remains modified in SIM vendor.

## Exact API and parent wiring

Existing signatures remain:

```rust
MicrostructureTracker::new() -> Self
on_fill(&mut self, timestamp_ns: u64, price: f64, quantity: f64,
        side: orderbook_core::types::Side, mid_price: f64, quoted_spread: f64)
resolve_markouts(&mut self, current_time_ns: u64, current_mid: f64)
snapshot(&self) -> MicrostructureSnapshot
```

New public snapshot fields (array order exactly 1s, 5s, 30s, 300s):

```rust
markout_values: [Option<f64>; 4]
markout_sample_counts: [u64; 4]
markout_unavailable_counts: [u64; 4]
markout_capacity_rejections: u64
```

Parent must maintain one tracker per instrument and route only matching native fill/quote facts; this API has no instrument parameter and cannot enforce caller routing. Unit test proves independent instances do not contaminate one another, including an out-of-order fill behind a newer fill. Do not describe this as instrument-aware keyed storage.

Parent must call resolve on bounded timer evaluations even without a quote, passing `f64::NAN` when quote missing/stale/gapped. Nonfinite or nonpositive current/fill midpoint produces no sample, increments that horizon's unavailable count, and permanently resolves that horizon; later quote cannot backfill it. Bare-price legacy API cannot infer quote freshness or historical gaps. If the parent never calls during a gap, first subsequent evaluation samples the then-current price for all still-due horizons; no exact-deadline interpolation or maximum lateness is claimed.

Use markout_values (None/null means no usable retained sample), not legacy markout_1s/5s/30s/5min zero placeholders. Counts are retained rolling sample counts, capped at 10000, not lifetime counts. unavailable and rejection counts are cumulative. Existing averages are over the last 10000 usable samples per horizon; queue RMSE likewise rolls over 10000. Rolling statistics push and snapshot are O(1); resolve scans at most 10000 pending records. Completed records are removed only after 300s evaluation.

Pending capacity is fixed 10000 per tracker. Full queue rejects the new metric observation and increments rejection count while existing fill/spread aggregates still update; no raw fill event is persisted here. Parent must detect counter increases, preserve original native fill evidence, and revoke new risk as required by OBSERVATION_QUEUE_V1. This owner supplies accounting evidence only; no risk-owner mutation or critical-event sink is implemented by the child.

No fill ID exists in this API. Exactly-once applies to each accepted on_fill invocation across repeated horizon evaluations. Parent still owns authoritative fill identity deduplication and must not forward a duplicate event twice. Existing sign and units are preserved: Bid `(mid_at_fill-current_mid)*qty`, Ask `(current_mid-mid_at_fill)*qty`; 300s adverse PnL accumulates usable samples exactly once.

## Acceptance boundary

SIM_SLICE_LOCAL_TESTS_PASS only. S2 stage not accepted by child. Caller integration, versioned binding fields, actual installed B1 behavior, Q1 quote/metrics, S6/Q2 fill/fee/close/stop and recovery predicates remain parent responsibilities and unexercised here.
