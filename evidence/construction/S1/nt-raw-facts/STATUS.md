# S1 NT raw facts — RED source staged; execution gated

Status: NOT COMPILED / NO RED OR GREEN CLAIM. Per parent concurrency instruction, no cargo check/test or release build was started. Production implementation remains unchanged pending parent-observed RED.

Only source modified: vendor/nautilus-trader/crates/adapters/binance/src/futures/websocket/streams/parse_exec.rs (one inline regression test).

Added test: futures::websocket::streams::parse_exec::tests::test_parse_account_update_preserves_explicit_zero_wallet

Exact input wire:
```json
{"e":"ACCOUNT_UPDATE","E":1700000000000,"T":1700000000001,"a":{"m":"WITHDRAW","B":[{"a":"USDT","wb":"0","cw":"0","bc":"-10"}],"P":[]}}
```
Expected assertion under old implementation: Option::expect("explicit zero wallet update must not be dropped") fails because zero wb is filtered. This is an expectation from source inspection, NOT an executed RED.

Parent-coordinated command proposal (do not run concurrently with another cargo build):
```sh
cd /root/lattice-native-integration/vendor/nautilus-trader
CARGO_BUILD_JOBS=1 CARGO_TARGET_DIR=/root/lattice-native-integration/runtime/nt-source-p9/target cargo test --offline -p nautilus-binance --lib test_parse_account_update_preserves_explicit_zero_wallet -- --nocapture
```
This command uses the required original target and does NOT request --release. No debug test executable exists; therefore this may require substantial dependencies. Parent should gate it under B1 rather than assume a bounded compile. Existing release executables are stale and were NOT rebuilt. Listing the new test in release/deps/nautilus_binance-99bc2b40983ee526 returned `0 tests, 0 benchmarks`, exit 0; that is NOT a passing test. The only discovered standalone runtime/equity-replay-harness.rs imports market-maker-rs circuit_breaker.rs and cannot execute this NT parser. No suitable existing NT standalone harness identified.

Validation performed: vendor git diff --check exit 0. Patch tool rustfmt check exit 0 with nightly-only configuration warnings. These are NOT compilation or test evidence.

Critical typed-boundary findings (messages.rs lines 525–633):
- BinanceFuturesAccountUpdateMsg and nested types derive Deserialize only, not Serialize.
- reason is AccountUpdateReason enum; unknown wire strings collapse to Unknown.
- B and P use serde(default): omitted vs explicitly empty arrays are already indistinguishable here.
- bc is Option<Decimal> with default: missing and null already collapse to None; explicit string "0" is Some(0).
- wb/cw are required Decimal fields: missing fails deserialization, never defaults to zero.
- P preserves s, pa, ep, optional bep, cr, up, mt, iw, ps as typed values; bep omission/null collapse to None.
- Parser accepts only &BinanceFuturesAccountUpdateMsg; original raw JSON, exact lexical decimal formatting, unknown reason tokens and original B/P presence cannot be truthfully recovered inside parse_exec.rs alone.

Next slice after parent actual RED: remove zero-wallet filter only, rerun same test GREEN. Then add a failing provenance/typed-facts test before implementation. Proposed info contract (NOT IMPLEMENTED / not yet frozen): source=PARTIAL_ACCOUNT_UPDATE; availability_unproven=true; financing_baseline_proven=false; raw_wire_available=false; B/P wire presence=UNKNOWN_AFTER_TYPED_DESERIALIZATION; available balance absent/null, not zero. Preserve typed reason, event and transaction times, all B facts including nullable bc, and all P facts. Generic total=wb/free=cw may remain only as explicitly labeled legacy compatibility mapping; cw is cross-wallet balance, NOT available/free collateral proof. Do not claim exact margins or full financing coverage from source. Raw/presence preservation requires a separately approved upstream raw-message boundary change; do not fabricate a raw JSON object by serializing typed fields.
