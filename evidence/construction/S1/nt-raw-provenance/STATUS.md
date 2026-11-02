# S1 NT partial account source provenance — awaiting parent RED

## Status

TEST STAGED ONLY. No Cargo, rustc harness, native installation, release build, network, or commit was executed. No RED/GREEN claim. Per delegated gate, production implementation is unchanged until parent runs and observes the exact regression test failing. Parent must resume this slice after actual RED; this is not a completed provenance implementation.

## Changed source

`vendor/nautilus-trader/crates/adapters/binance/src/futures/websocket/streams/parse_exec.rs`

Only new inline test:
`futures::websocket::streams::parse_exec::tests::test_parse_account_update_preserves_partial_source_provenance`

The test exercises real serde message deserialization and the existing real parser (no mock). It requires preservation of unknown reason text, decimal strings, absent bc versus explicit null, missing bep, full B/P and unknown envelope/account/position fields, exchange event/transaction timestamps, and honest provenance in AccountState.info. Existing balance mapping remains compatible, margins remain empty. All referenced production APIs already exist; no deliberately undefined symbol is used to manufacture a compile failure.

Expected behavioral failure from source inspection (NOT observed execution): `state.info.as_ref().expect("partial source provenance must be retained")`, since the existing parser creates AccountState without info. Earlier assertions check the existing legacy balance behavior and event time.

## Parent serial RED command

Run under B1 with no other Cargo process:

```sh
cd /root/lattice-native-integration/vendor/nautilus-trader
CARGO_BUILD_JOBS=1 CARGO_TARGET_DIR=/root/lattice-native-integration/runtime/nt-source-p9/target cargo test --offline -p nautilus-binance --lib test_parse_account_update_preserves_partial_source_provenance -- --nocapture > /root/lattice-native-integration/evidence/construction/S1/nt-raw-provenance/parent-red.log 2>&1
```

Record the command exit code separately; a compile error is not behavioral RED. Do not implement until expected test failure is confirmed. Use the same command for GREEN with a separate parent-green.log after implementation. Existing explicit-zero-wallet and all account parser tests must then be rerun.

## Interface inventory / proposed first tracer contract

Existing, unchanged signatures:
- `BinanceFuturesAccountUpdateMsg`: serde Deserialize typed account source.
- `parse_futures_account_update(&BinanceFuturesAccountUpdateMsg, AccountId, Currency, UnixNanos) -> Option<AccountState>`: compatibility account parser.
- `AccountState.info: Option<Params>`: existing venue-specific data transport.
- dispatch ACCOUNT_UPDATE branch invokes parser and emits AccountState only if Some. No order/fill dispatch changes permitted.

New info contract required by staged test (NOT implemented yet):

```text
info.binance_futures_account_update.source = "PARTIAL_ACCOUNT_UPDATE"
info.binance_futures_account_update.representation = "DESERIALIZED_JSON_VALUE"
info.binance_futures_account_update.margin_fields = "UNPROVEN"
info.binance_futures_account_update.source_payload = original decoded input serde_json::Value
```

This source_payload must be captured during original account message deserialization, before typed defaults/enums erase information. It is semantic JSON, NOT lexical/raw wire bytes: object order, whitespace and lexical JSON number spelling are not promised. Original string values are preserved. Do not serialize typed structs to reconstruct a supposed raw payload. Keep old typed fields and old parser behavior.

Suggested minimal next implementation after observed RED: account-message-only custom Deserialize via a private wire helper preserving original Value alongside the existing typed fields, then info attachment inside parse_exec. Check explicit struct-literal callers before adding a field. No generic message-wide deserializer changes or handler/order/fill changes are in scope.

## Findings and next gated tracer bullets

- Current AccountUpdateData B/P default missing arrays to empty: typed values cannot prove source presence.
- Unknown reason collapses to AccountUpdateReason::Unknown.
- bc missing, null, and empty string collapse to None; bep missing/null collapse to None. Preserve source Value for these distinctions.
- wb/cw remain required; do not make missing values zero or silently relax existing errors.
- Source E/T are required and i64; ts_event may fall back to init for invalid time in existing parser. Provenance must retain source E/T separately and must not claim fallback as exchange time.
- cw remains legacy free mapping, NOT evidence of available collateral or margin readiness.
- Account-only/position-only messages currently return None when B is empty/absent. After first tracer GREEN, add a separate failing test and bounded source-fact helper/dispatch path for these messages without changing the ordinary parser's None behavior. Do not fabricate balances to force AccountState emission.
- Next REDs after first GREEN: missing B versus explicit B=[]; missing P versus P=[]; position-only source propagation; invalid-time provenance; required-field rejection unchanged; explicit zero regression. No new ledger, financing baseline or exact account-margin claim.

## Local verification actually performed

- `rustfmt --edition 2024 crates/adapters/binance/src/futures/websocket/streams/parse_exec.rs`: exit 0; stable-toolchain warnings for nightly-only repository formatting settings.
- `git diff --check`: exit 0.
- Scoped diff stat: parse_exec.rs only, 54 insertions; messages.rs/dispatch.rs untouched.

Unrelated existing parent/sibling modifications in execution/http and common/cache/infrastructure were left untouched.
