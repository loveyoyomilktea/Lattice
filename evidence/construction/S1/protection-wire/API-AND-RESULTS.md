# S1 protection wire — SOURCE_WRITTEN / B1_COMPILE_AND_LOAD_PENDING

## Real execution, not source PASS

- Before production changes: `LATTICE_REQUIRE_PROTECTION_V2=1 .venv/bin/python -m unittest discover -s tests -p test_protection_restore_v2.py -v`: exit 1, one real assertion failure for missing new_v2/export_state/restore_state/observe_reported_income_equity_v2. `01-loaded-red.log`. This is feature absence in OLD loaded target/release/lattice_py.so ONLY.
- After source edits, same unittest command without require environment: 7 tests, 1 old-V1 negative PASS, 6 NOT_LOADED skips. `02-not-loaded.log`. NO new-source behavior is validated by this run.
- `rustfmt --edition 2024 --check crates/lattice-py/src/protection_owner.rs` and scoped `git diff --check` pass (03-static.log). Parsing/format only, not Rust typechecking.
- No cargo, release build, network, commit, lib.rs/app/MMRS/NT/manifest changes. Initial runner discovery found no bare python or pytest; stdlib unittest avoids installing anything.

## Exact Python API

Existing class remains PersistentProtectionOwner; V1 constructor/from_equity_fraction/update APIs remain. V2 selected ONLY by static constructor:

```
PersistentProtectionOwner.new_v2(*, config: dict[str,str], identity: dict[str,str],
    initial_equity: str, timestamp_ms: int, day_id: int)
owner.observe_reported_income_equity_v2(*, total_margin_balance: str,
    income_rows: list[dict[str,str]], start_ms: int, end_ms: int, now_ms: int,
    asset: str, day_id: int, flow_id: str, income_complete: bool,
    fetch_receipt: str) -> str  # newly attributed signed external flow
owner.export_state() -> dict
PersistentProtectionOwner.restore_state(*, state: dict,
    expected_config: dict[str,str], expected_identity: dict[str,str])
```

Config EXACT six fields (all text; integer fields canonical unsigned text):
max_daily_loss_amount, max_volatility, max_consecutive_losses,
rapid_drawdown_threshold, rapid_drawdown_window_ms, cooldown_duration_ms.

Identity EXACT five nonempty text fields: account, environment, currency,
policy, source_cut. Policy EXACT MMRS_CASHFLOW_NEUTRAL_V2. Constructor source_cut
is initial zero-flow cut; each accepted observe sets source_cut=flow_id. Currency
is validated uppercase asset code and must match income asset. Trusted day_id is
caller supplied, no local-clock inference. All timestamps ms, decimals text.

observe requires end_ms == now_ms and complete inclusive contiguous interval.
income_complete=True MUST come from independent fetcher pagination/completeness
validation, never rows count. fetch_receipt must equal interval flow_id and be
nonempty; this binds the fetcher assertion to a cut, NOT authentication or a
verifiable remote proof. Fetcher remains responsible for actual independent
completeness evidence. Raw rows use existing native income checkpoint for IDs,
classification and dedupe, never a Python equity ledger. Native MMRS V2 owns all
neutral accounting. Checkpoint commits only after MMRS accepts; errors halt Active
but preserve existing halt/cooldown. Exact same-time replay sends original flow to
native idempotency validation while returning zero newly attributed flow.

Full state EXACT seven fields:
- schema_version: int = 2
- identity: above five-field dictionary, latest source_cut
- native_state_json: native export_state_json text, complete MMRS schema/config/
  state/history/cursor/accounting; not snapshot observation
- last_timestamp_ms: int risk high watermark
- last_equity_report_ms: int independent account-report high watermark
- equity_baseline_ms: int initial equity baseline
- income_checkpoint: null only for initial cut, otherwise dictionary with exact
  existing seven fields schema_version/asset/baseline_ms/end_ms/
  last_equity_report_ms/total_margin_balance/seen; seen entries are
  (tranId, incomeType, asset, income decimal text, time_ms).

Restore calls CircuitBreaker::restore_state_json(json, expected_config) first,
requires native V2 policy and cursor, identity exact expected match, cursor flow_id
and report time match wrapper cut, watermark ordering and baseline validity,
checkpoint currency/end/report/baseline/equity consistency. No fallback to a fresh
Active owner. Caller must authenticate persistence and independently bind expected
identity/config/source-cut; passing values copied from untrusted state is NOT a
trust boundary. State digest/identity/receipt are NOT authenticated remote proof.

V2 legacy update and legacy income observe reject; legacy reset rejects and cannot
clear V2 halt/history. snapshot remains observation-only and its legacy
owner_persistence_supported=false is deliberately retained: use explicit full
export_state/restore_state APIs instead.

## Parent B1 required

PyO3 manifest currently does NOT enable market-maker-rs serde feature (vendor
default=[]). Parent must enable it in its authorized build wiring or use Cargo
feature activation `--features market-maker-rs/serde`; this leaf cannot edit
manifests. Native JSON methods require that feature. No Rust compile performed;
PyO3 type extraction/conversion and all V2 behavior remain B1 pending.

After parent builds and installs correct target/release/lattice_py.so:
`LATTICE_REQUIRE_PROTECTION_V2=1 .venv/bin/python -m unittest discover -s tests -p test_protection_restore_v2.py -v`
Require no skips, plus existing protection suites. New behavior tests include
full native/checkpoint roundtrip, halted continuation, native exact replay,
initial Active native restore, identity/config/schema/native tamper, missing
fields/checkpoint/watermarks, independent completeness negative, V1 nonzero-flow
negative and V2 legacy API isolation. No Production or persistence-auth PASS.
