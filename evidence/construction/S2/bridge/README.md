# S2 bridge leaf — local source verification

Scope: only SimAttribution bridge structs/methods in `crates/lattice-adapter/src/lib.rs`, new `crates/lattice-adapter/tests/sim_attribution_v2.rs`, and this evidence directory. No PyO3/app/NT/vendor edits, commit, network, install or live execution by this child. Existing other writers' changes preserved.

## Actual verification

All cargo commands: `cargo test --offline --target-dir target -j 1 -p lattice-adapter` (debug), with `--test sim_attribution_v2 [filter]` during tracer bullets. Parent NT common uses a different target. SIM source child had already completed; no SIM build was active at discovery.

- 01 cross-instrument RED: actual assertion -900 != 0 (ETH quote incorrectly resolved BTC fill).
- 02 first GREEN attempt: compile error because upstream tracker has no Default. 03 corrected constructor GREEN (1 passed).
- 04 fill-history RED: 10001st fill erroneously accepted; 05 GREEN (2 passed).
- 06 economics RED: 10001st native realized-PnL string erroneously accepted; 07 GREEN (3 passed).
- 08 V2 API RED: missing public fields/method. 09 runtime RED after minimal API shape: all unavailable vs expected independent 5s value. 10 GREEN (4 passed).
- 11 byte-bound RED: oversized commission accepted. 12 next instrument-bound RED after byte bound implemented: 257th instrument accepted.
- 13 first full run caught regression: latched economics overflow blocked subsequent quote registration used for continued monitoring. Corrected to permit bounded quote monitoring while fill/economics stay latched; 14 full GREEN.
- 15 final full run exit 0, **297 passed / 0 failed**, 42 suite summaries (including zero-test lib/doc suites). **5 bridge tests pass**. `tests.json` computed from real log summaries.
- 16 static checks: independent exit results in `static-checks.json`; rustfmt uses skip_children to avoid modifying unrelated modules. Dependency orderbook-core emits its existing eight compiler warnings; no suppression or vendor fixes.

## Exact caller API

Existing signatures and all legacy fields remain. New public type:

```rust
#[derive(Debug, Clone, PartialEq)]
pub struct SimAttributionMetricsV2 {
    pub markout_values: [Option<f64>; 4],
    pub markout_sample_counts: [u64; 4],
    pub markout_unavailable_counts: [u64; 4],
    pub markout_capacity_rejections: u64,
}
```

`SimQuoteObservation` and `SimAttributionSnapshot` each add `pub metrics_v2: SimAttributionMetricsV2`. Snapshot also adds `pub fail_closed: bool` and `pub history_capacity_rejections: u64`.

New method:

```rust
pub fn resolve_markouts(
    &mut self,
    instrument_id: &str,
    ts_event: u64,
    current_mid: Option<f64>,
) -> Result<(), QuotePlanError>
```

Unknown instrument returns InvalidInput without creating an owner. Pass None for missing/stale/gapped midpoint on caller timer evaluations; forwarded as NaN to native tracker. Some(nonfinite/nonpositive) is likewise unavailable upstream. Timer does not update cached quote or quote_updates. No freshness inference, deadline interpolation, automatic scheduling or duplicate fill identity ownership is added. Caller must evaluate gaps before later valid quotes, invalidate stale quotes itself, and deduplicate native fill events before forwarding.

Arrays are in exact order **1s, 5s, 30s, 300s**. None must become Python None/JSON null; preserve Some(0.0) as an available zero. Counts and values are the upstream retained rolling statistics, not lifetime sample counts. Unavailable/capacity counts are cumulative. One MicrostructureTracker per instrument in a HashMap owns markout state; latest quote cache is not an orderbook.

Quote `metrics` and `metrics_v2` are now **instrument-local**. Explicit snapshot metrics are aggregate: horizon average weighted by each native tracker's retained sample count; counts/unavailable/rejections sum across owners, spread/adverse PnL sum. Legacy absent markout remains 0.0; prefer V2 availability. Single-instrument behavior/legacy names and types preserved. Adding fields breaks exhaustive external Rust struct literals/destructuring unless updated/use `..`; method callers are unchanged.

PyO3 follow-up must explicitly expose `metrics_v2` (suggest binding key `metricsV2` if that is the parent schema), both status fields, and timer entrypoint. This Rust leaf introduces no Python schema/serialization. Existing manual binding conversion will otherwise silently omit new fields. Avoid calling full snapshot for each quote: quote observation already contains both small metric structs, no history arrays copied.

## Bounded native facts and fail-closed handling

Limits: 10000 accepted fills total per bridge (bounds both original role-deviation Vecs and commission Vec), 10000 native realized-PnL strings, 4096 UTF-8 bytes per commission/PnL/instrument string, 256 instrument owners. No eviction, truncation, automatic reset or drain. Original native commission/PnL strings remain byte-for-byte intact for accepted events; existing deviation observations/means/sample counts remain. No invented PnL/fee facts or additional fill store.

On capacity/byte overflow: return `QuotePlanError::InvalidInput` with `SIM_HISTORY_CAPACITY` prefix, increment `history_capacity_rejections`, latch `fail_closed = true`; rejected observation is not sent to native tracker or appended and accepted fill/quote counts do not increase. Subsequent fill and Some(realized-PnL) observations also reject and increment rejection count. `on_position_closed(None)` remains a no-op. Existing and bounded new quote monitoring/timer resolution continue after latch; successful quote is **not** risk permission.

Caller must preserve the rejected original NT event in its authoritative external event sink and revoke new risk on any such error/latched status; do not swallow it. This bridge is accounting evidence, not a risk-owner mutator. Status is visible on explicit snapshot; errors surface immediately without copying history. Default strict fail-closed stop after capacity requires deliberate caller recovery/reconstruction from native evidence; no claim of indefinite retention.

Native pending capacity is also 10000 per tracker and V2 propagates its rejection counter. Bridge's conservative global fill bound prevents exceeding that native pending capacity through normal public API; hence bridge overflow uses the separate history rejection counter and native counter remains zero in the tested bridge boundary case.

No S2 stage/live/caller acceptance is claimed. Parent still owns binding integration and runtime risk enforcement.
