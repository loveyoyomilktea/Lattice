# Multi-symbol canonical lifecycle STEP 2

evidence_class=HISTORICAL_ONLY
source_revision=not_recorded_in_original_document
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

## Current parent-verified result: IN_PROGRESS / partial

User accepted same execution LiveNode independent read-only caller, local evidence layered. Parent loaded-wheel test proved concurrent second hosted node throws `another LiveNode is already running on this event loop`; no second process/NT change was used. A real no-client running LiveNode was queried for BTC/ETH/SOL: each orders_open/positions_open/orders_inflight=0 while task_done=False; stop followed readback and completed with exit 0 (20-second bounded await accommodates native default 10-second residual drain). This is runtime query/ordering evidence, not order-enabled lifecycle evidence.

Parent repaired untested child changes: first canonical run had 4 failures/104 passes; current verified run is 112 passed in 9.20s, full Python 181 passed in 17.74s; compileall/diff exit 0. App git blob `ad604f57e46ba5ef47f2bec2a8dbd5efd6a8190a`; tests `b4a5509d00d0d3bb6c773ccd99a326bb38f2f4fd`. No NT/Rust/vendor edits, wheel build, network/orders/credentials invocation.

Current code: account-scope per-symbol three queries with timestamp; same-node readonly caller before handle.stop, final cleanup recheck; native absolute residual sizing with pending order-ID dedup, native closing side, fail-closed ambiguous position side; retry only after native flatten terminal, bounded one retry; late-cycle event marks recovery_requested and drain requested, coordinator calls owned native residual drain; cancel intents dedup; _finish freshly rechecks native states. Readback CLEAN_LOCAL requires exact instrument scope/time/all three zero plus before-shutdown flag; remote proof remains null. Aggregate requires admission/entry/fill/flatten/position closure/cycle plus explicit local triple readback. Synthetic complete receipt regression proves classifier only, never real fill evidence.

Remaining acceptance gaps: 2-/3-symbol tests currently instantiate exact strategy/LiveNode and cover local callbacks/observations, NOT complete entry->native fill->flatten->reconciliation->readback execution. Existing Sandbox native execution client is loaded, but no verified public local instrument/typed quote ingestion path into canonical LiveNode DataEngine has yet been found; Cache exposes no native add_position/add_instrument and node exposes no execution engine process endpoint. Do not replace this with mock lifecycle owner/backtest/new runner. Recovery wiring and successful-shutdown coordinator have source/local component coverage, not real fill recovery acceptance. Execution timeout/error may emergency stop with nonzero; that stays FAIL_CLOSED, not successful shutdown. Post-cleanup remote confirmation unavailable in Local. Step2 not PASS, Testnet NOT_RUN.


Native Sandbox/local data-path read-only investigation completed (`deleg_2cc15084`). Parent loaded-interface readback confirmed `live.LiveDataClient=False`, `data.DataClient=False`, and LiveNode has no public process/publish/add_instrument/add_data ingestion methods. SandboxExecutionClientFactory and add_simulated_exec_client exist; this proves registration availability only. Investigator found no existing local Native DataClient/factory in project tests or loaded wheel to feed instruments plus typed QuoteTick/TradeTick into that same node's DataEngine. TestDataProvider creates fixture data but does not register a feed. Exact acceptance blocker is the existing public native local feed/ingestion caller, not NT multi-symbol capability or reconciliation receipt API. This is a bounded inspected-interface result, not proof no alternative exists anywhere. Do not authorize NT changes or replace canonical LiveNode with backtest/mock owner. Current app/tests hashes unchanged after audit; Local component gates remain 112/181, complete 2-/3-symbol fill lifecycle remains NOT_VERIFIED.

## Authorized Python-only lifecycle completion update

The canonical strategy now performs explicit per-config-symbol native Cache
observations for `orders_open`, `positions_open`, and `orders_inflight`. Only
all-three-empty local observations set `fresh_nt_reconciliation_clean` or
`cleanup_verified`; these fields are local observations and do not claim
remote provenance. Flatten cycle completion is deferred until the same native
queries are clean, including callback ordering where `OrderFilled` precedes
`PositionClosed`. A flatten timeout/cancel permits one bounded retry using a
reduce-only order; residual quantities keep the symbol and account lifecycle
incomplete and prevent successful shutdown.

The exact canonical strategy helper validates both two- and three-symbol
scopes with real NT `LiveNode` registration and native router objects. The
loaded NT hosted runtime permits only one concurrent `LiveNode.run_async` per
process; this Step2 therefore uses the accepted same-`LiveNode` independent
read-only caller against the same native Cache, with a fresh per-symbol triple
snapshot before execution stop and a final cleanup recheck. These are local
observations only: they do not claim remote verification. The loaded Cache
also exposes no public mutation/injection path for a complete local venue
fill/flatten lifecycle, so no complete 2-/3-symbol fill/flatten execution is
claimed. No mock lifecycle owner, second hosted node, network, credentials,
Testnet, NT/Rust, wheel, or build work is part of this update.

Status: IN_PROGRESS, fail-closed. No Testnet/network/order-enabled invocation was performed.

## Current caller remediation: Local verified, Step2 incomplete

This section supersedes earlier readback/aggregate PASS semantics. Removed the self-created mandatory `LiveNodeHandle.reconciliation_receipts` startup dependency; availability is now observation only, not authorization. Added an early required-config check (RED KeyError -> explicit ValueError before clients/network). Existing independent readback node is now constructed before the multi-symbol return, subscribes every configured instrument and passes exact instrument scope to `run_bounded_network_phase`. New `instrument_cache_readback` snapshots account-wide orders/positions per instrument with a timestamp before helper stop; no strategy filtering can hide foreign exposure in independent readback. Execution flatten/reconciliation snapshots are collected before node.dispose resets Cache; snapshot failure is propagated and never replaced by clean facts.

Corrected two demonstrated false PASS paths: legacy `remote_reconciliation_exercised=True` (derived from running) plus empty Cache no longer verifies remote zero; NONZERO/false remote-zero, remote error and empty scope cannot aggregate PASS. Missing counts remain UNKNOWN, not NONZERO. Helper exercised flags are false without completion evidence; per-symbol remote verification remains null. Aggregate requires reconciliation remote verification and verified completion provenance, which current serializers do not supply; current synthetic clean receipt tests therefore remain PARTIAL_UNKNOWN. Existing native Rust aggregation source is scope/terminal completeness, not lifecycle success; this work modifies only Lattice receipt classification.

RED/GREEN: missing exact-scope snapshot, snapshot-before-dispose wiring, legacy running inference, NONZERO aggregate, missing configuration, and unproven clean aggregate. Local actual NT Cache snapshot coverage and exact canonical strategy tests plus AST caller/order checks; no complete 2-/3-symbol lifecycle claim. Latest canonical 103 passed in 7.34s; full Python 172 passed in 15.66s; compileall and git diff --check exit 0. App blob `3854c7ab08be79ce9a759939272179e2b7176bfc`; tests `6b71c8df1ac4f08e68be5f08d5aab26dfdf317c1`. No NT/Rust changes, wheel builds or network/order invocation.

Latest verification supersedes the preceding snapshot: canonical 104 passed in 7.80s, full Python 173 passed in 15.54s; compileall/diff exit 0. App `877768635986f9b1da8f17a61c9a8bd009720b3b`, tests `9920dcd35fb94d77eebf8d376fc55cc8dd98781e`. Added real NT timer RED/GREEN: `_finish` previously removed max-runtime before cleanup verification; now retains that timer and sibling state, records cleanup_requested, and cancels max-runtime only after cleanup_verified. This is bounded-deadline preservation, not cleanup completion. The previous statement that `_finish` cancels max-runtime early is resolved in this revision.

Further caller verification: canonical 105 passed in 7.27s; full Python 174 passed in 16.68s; compileall/diff exit 0. App `e1ef5e0200cde7df91ec3016fa201546137444ec`; tests `6aa8e6803970dfdd614c78cf7d749cd519249c8b`. Canonical submissions now use existing `register_cycle` in all three paths and callbacks use `route_info`; late prior-cycle events set sticky failure/account block without mutating current cycle state. RED/GREEN behavioral callback test and submission ordering check pass. This is late-event fail-closed isolation, not recovery of late residual exposure. No Rust/API/artifact changes.

Loaded NT inspection: LiveNode exposes cache/handle but no reconciliation/ready/start completion query, LiveNodeHandle has no matching completion methods. Read-only interface audit completed (full report `/root/.hermes/cache/delegation/subagent-summary-0-20261007_090058_794298.txt`). Installed rc4 exposes handle running/stopping/state/stop and instrument-scoped Cache orders_open/positions_open/orders_inflight; run_async completion is shutdown completion, not reconciliation acknowledgement. No exposed explicit reconciliation completion/complete account coverage query was found in inspected LiveNode/handle/Cache interfaces. This does not imply NT lacks multi-symbol reconciliation, and does not authorize NT changes. Exact unavailable proof: successful reconciliation completion, complete report coverage, account/request/response provenance, and instrument-scoped all-zero coverage. Vendor receipt draft is not loaded and coverage remains false. Audit caller observations are stale relative to current app blob e1ef5e0200cde7df91ec3016fa201546137444ec: legacy running inference, multi-symbol readback early return, post-dispose per-symbol cache reads and single-instrument readback subscriptions have been addressed above. Still open: fresh_nt_reconciliation_clean inferred from cache emptiness and execution shutdown preceding independent readback. Do not invent verified completion strings. Open blockers: cleanup_verified has no assignment; late-cycle residual recovery unresolved; residual flatten sizing/retry unresolved; execution still disposed before independent readback, so shutdown-before-remote-zero requirement is not met. Step2 IN_PROGRESS/BLOCKED; Testnet stages NOT_RUN. The relocated independent readback is caller wiring, not runtime venue proof.

## Overall receipt aggregation implementation: Local verified

Added `BoundedOrderLifecycleStrategy.aggregate_receipts(per_symbol, configured_symbols)` as the Python application-layer aggregate caller. It checks exact configured scope and rejects missing, foreign, duplicate, failed and incomplete symbols with `FAIL_CLOSED`. A complete target set with unknown reconciliation/readback evidence is `PARTIAL_UNKNOWN`; only complete local facts with explicit clean reconciliation/readback evidence can be `PASS_LOCAL`. The aggregate reports configured/observed symbols, missing/foreign/duplicate/failed/incomplete/unknown lists, target completeness, and remote-zero status. It is wired into the canonical multi-symbol receipt at top-level `overall` and `acceptance.overall_receipt`; Rust router remains identity/lifecycle owner and does not become a second receipt database.

RED: strategy had no Python aggregate caller. GREEN: exact canonical strategy tests cover complete local PASS, unknown readback, missing target, foreign target, and duplicate configured target. The test does not create a mock lifecycle owner or alternate runner. Aggregate input is already serialized per-symbol observation; it does not infer fills, positions, reconciliation or remote state.

Verification: focused aggregate test passed; canonical 101 passed in 6.52s; full Python 170 passed in 16.15s; compileall and git diff --check exit 0. App blob `e6bdb34bb21b19b04f992131faaa19c0d8f8ff99`; tests blob `b3077a426159fd74bd7e63af2a43be40568a11e8`. PASS_LOCAL for exact-scope aggregation logic and wiring. No NT/Rust edit, wheel build, network/order-enabled invocation. Step2 remains IN_PROGRESS and fail-closed: the canonical multi-symbol branch still emits `MULTISYMBOL_READBACK_NOT_RUN`, so its actual overall result cannot be promoted to PASS. Complete flatten drain/retry, late-cycle routing, per-symbol independent readback execution, explicit reconciliation acknowledgement, and same-canonical 2-/3-symbol lifecycle acceptance remain outstanding.

## Independent readback receipt implementation: Local verified

Added `SymbolObservation.readback_receipt(observation)` and wired `per_symbol.readback` in the canonical multi-symbol receipt. It preserves symbol/instrument scope, network start, bounded shutdown, remote error, observed open-order/position counts, and lifecycle failure. Status is `CLEAN` only when the supplied existing observation explicitly reports reconciliation exercised and clean counts; nonzero counts produce `NONZERO`; clean counts without explicit reconciliation evidence remain `UNKNOWN`. `remote_zero_verified` is null unless that explicit observation is present, and unavailable multi-symbol readback is emitted as `MULTISYMBOL_READBACK_NOT_RUN` rather than inferred clean.

RED: missing serializer. GREEN: exact canonical strategy test passes with node-running and empty-cache facts while reconciliation evidence is false, preserving `UNKNOWN` and null remote verification. Canonical multi-symbol wiring emits a per-symbol unknown readback until the existing independent readback caller is actually run for each configured instrument. This slice does not create a second runner or readback owner.

Verification: focused readback test passed; canonical 100 passed in 6.68s; full Python 169 passed in 15.29s; compileall and git diff --check exit 0. App blob `9ef723fd9ac49949c211c7fc3d8892275cdca6a3`; tests blob `8f1d1b02008e1349f4ad731392586f36d244fe69`. PASS_LOCAL for readback receipt serialization and unknown-state wiring. No NT/Rust edit, wheel build, network/order-enabled invocation. Step2 remains IN_PROGRESS. Existing single-symbol independent readback node still does not establish a per-symbol 2-/3-symbol readback run; remote zero and exact-scope successful readback remain unproven. Next field: exact-scope overall aggregation from all per-symbol receipts, preserving any unknown, failed or incomplete symbol.

## NT reconciliation receipt implementation: Local verified

Added `SymbolObservation.reconciliation_receipt(cache, strategy_id)` and wired canonical `per_symbol.reconciliation`. It uses existing NT Cache observations scoped by instrument and strategy, emitting open order/position counts, `CLEAN` or `NONZERO` local status, the current lifecycle failure, and explicit evidence fields. `remote_verified` remains null and `completion_evidence` is `UNAVAILABLE` because current Lattice caller has no explicit successful account reconciliation acknowledgement. Empty Cache is therefore a local clean observation only; `node.is_running` is not consumed as reconciliation proof.

RED: missing serializer; then missing canonical receipt wiring. Tests use real NT Position objects and a read-only cache view with instrument/strategy assertions. They cover nonzero position, clean after closure, and unknown remote proof. No NT core/API changes, wheel build, network or order-enabled invocation.

Verification: canonical 99 passed in 7.35s; full Python 168 passed in 16.61s; compileall and git diff --check exit 0. App blob `bc938f54caf0613b4cd64b3ea814e8a6184538a6`; tests blob `fb06a640cd728466f66911cccab170a2c4c6662c`. PASS_LOCAL for the Lattice reconciliation observation slice; Step2 remains IN_PROGRESS. Existing `run_bounded_network_phase` scalar still contains legacy `remote_reconciliation_exercised` inference from node running and must not be promoted to receipt proof. Next field: independent readback result for every configured symbol, preserving unavailable/unknown state and exact instrument scope. Complete flatten drain, reconciliation acknowledgement, 2-/3-symbol lifecycle and overall aggregate remain outstanding.

## Flatten receipt implementation: Local verified

Added `SymbolObservation.flatten_receipt(cache, strategy_id)` and wired canonical `per_symbol.flatten`. Native current flatten fields: client/venue IDs, submitted and order-specific submit-event count, status/closed state, terminal event/reason, reduce-only flag, requested/filled/leaves quantities, and independent failure. Position observation uses existing NT Cache with instrument+strategy scope: open-position count, sum of absolute native position quantities (no hedge-leg netting), tracked position closed state. Missing tracked position remains closed=null even when Cache is empty. `remote_zero_verified=false`; local Cache facts do not prove remote reconciliation or independent readback. Serialization creates no lifecycle owner and makes no cleanup decisions.

RED: missing serializer; then missing canonical receipt call. Behavioral tests use exact canonical classes, real local NT orders and their submitted/accepted/partial-fill/cancel events. Real NT Position objects are opened, partially reduced and closed through fills; a read-only test view exposes those native objects and validates instrument/strategy query scope, not a mock lifecycle owner or complete canonical execution. Checks cover independent sibling unknown state, entry/unrelated-event exclusion, partial filled/leaves quantities, cancellation with sticky failure, residual quantity and tracked position closure.

Verification: canonical 99 passed in 7.22s; full Python 168 passed in 15.32s; compileall exit 0. Initial diff check detected extra EOF blank line, fixed; final git diff --check exit 0. App blob `a8fa1ecded063d3a9107fbbef310983c1987ff02`; tests blob `636e7ff9ea948d3bb46722571f16514c6b76afc6`. PASS_LOCAL for flatten receipt only; Step2 remains IN_PROGRESS. No NT/Rust edit, wheel build, network/order-enabled invocation in this slice. Current-order/cycle snapshot only. Outstanding flatten residual sizing/retry, late-cycle routing, bounded cleanup/drain and shutdown gates remain unverified. Next receipt field: existing NT reconciliation result, preserving unknown where completion evidence is unavailable; independent readback and exact-scope aggregate follow. Complete 2-/3-symbol lifecycle acceptance remains outstanding.

## Fill/no-fill receipt implementation: Local verified

Added `SymbolObservation.fill_receipt()` and wired `per_symbol.fill` in the existing canonical receipt. Source is the current NT entry order: client ID, requested quantity, actual filled quantity, native closed state, observation, and independent sticky failure. Observations are NOT_SUBMITTED, UNKNOWN (submitted but native order unavailable), PENDING_NO_FILL, NO_FILL (native closed and zero filled), PARTIAL_FILL, FULL_FILL. Missing quantities remain null. No outcome implies lifecycle success; rejected/denied zero-fill orders retain failure. This slice describes the current entry, not completed-cycle history.

RED: missing serializer (AttributeError), then missing canonical receipt wiring. Tests use exact canonical nested classes and real local NT orders with submitted/accepted/fill/cancel events, not a mock lifecycle owner. Test setup required valid NT state transitions and quantity precision 0.010 for partial fills 0.004/0.006. Local tests cover unknown/unsubmitted, open zero-fill, terminal zero-fill, partial/full quantity and failure independent of fill outcome.

Verification: canonical 97 passed in 7.05s; full Python 166 passed in 15.09s; compileall and git diff --check exit 0. App blob `3a157326741bcc2d45bdf4fe3f0670491ea38bf1`; tests blob `9de05b5c9a042fb5f2756deebb37d58db72bfe3c`. No NT/Rust edits, wheel build, network/order-enabled invocation in this slice. PASS_LOCAL for fill serialization; Step2 overall IN_PROGRESS. Next field: flatten submit/terminal, native residual/position closure observations. Reconciliation/readback and exact-scope aggregate, complete 2-/3-symbol lifecycle acceptance remain outstanding.

## Authoritative Step2 scope clarification

User scope: Step2 is Lattice-side multi-symbol terminal/flatten/reconciliation/readback/per-symbol receipt and overall aggregation in `app/lattice_live.py` / `BoundedOrderLifecycleStrategy`. Use existing NT interfaces. Native NT receipt API changes, coverage/timestamp/schema extensions, NT wheel builds/installs, cargo checks and vendor unit tests are excluded from Step2 implementation and acceptance. Earlier vendor draft remains separate, unaccepted work; do not continue it as a Step2 dependency.

Initial scope review found admission observations in contexts but absent from receipt; the admission slice below now implements that output. Per-symbol fill/no-fill classification, flatten terminal/native position closure, explicit NT reconciliation result, independent readback result and success-aware exact-scope overall aggregation remain incomplete. The multi-symbol branch still returns before the existing single-symbol readback node is constructed.

Next field after admission: per-symbol entry submit/terminal, including order identity and rejection/denial classification. Then extend remaining lifecycle/readback fields and same-canonical 2-/3-symbol local behavioral acceptance.

No NT modification is required to implement Lattice observation/receipt aggregation and instrument-scoped existing-cache readback. However the existing helper assigns `remote_reconciliation_exercised` from `is_running`, and quote callback assigns `fresh_nt_reconciliation_clean` from cache emptiness. Neither is explicit successful reconciliation acknowledgement or fresh remote-zero proof. Preserve unknown/unverified fields rather than manufacturing PASS. A local 2-/3-symbol complete venue lifecycle has not been run; local callback tests and independent NT Cache observations must retain their actual evidence boundary. Any stronger missing NT capability, if truly needed after exhausting existing APIs, is a separately scoped task, not silently included in Step2.

## Admission receipt implementation: Local verified

Implemented `SymbolObservation.admission_receipt()` and wired it into the existing canonical `per_symbol` receipt. Metadata includes attempted/allowed/status/max_notional/source/reason; venue includes attempted/allowed/reason and detached observed result. Not-attempted venue admission remains allowed=null, with denial/terminal/failure reason preserved. Serializer does not authorize orders or own lifecycle decisions.

Tests load the exact nested canonical classes and register them with real local NT LiveNode; local test inputs exercise accepted/denied/not-attempted receipt serialization and detached snapshots, not venue admission or order lifecycle proof. RED observed twice: missing serializer, then missing canonical receipt call. GREEN: 2 new tests; focused canonical 93 passed, full Python 162 passed in 14.88s; compileall passed. Initial diff check found extra EOF blank line; corrected, final diff check exit 0 and targeted rerun 2 passed. No NT/Rust changes, wheel build, network, credentials or orders in this slice.

Current app blob `594b8860c69d7635271c134ca213fc3fd2c8345c`, tests blob `3eca8921530cc7b84f3f48c1288d72c911c03f1b`; base HEAD unchanged. Earlier provenance/results below are historical snapshots. Admission receipt slice PASS_LOCAL; Step2 remains in progress. Next field: per-symbol entry submit/terminal with order identity and rejection/denial classification; 2-/3-symbol complete lifecycle acceptance remains unexecuted.

## Entry receipt implementation: Local verified

Added `SymbolObservation.entry_receipt()` and wired canonical `per_symbol.entry`. Fields: native client/venue order IDs, submitted, entry-only submit-event count, native status, observed terminal flag, canceled/expired/rejected/denied terminal event and reason. Unsubmitted entries keep IDs/status null; fully filled state is represented by native order status rather than inventing a terminal callback. Event filtering uses the current native entry ID, excluding flatten events. `on_order_rejected` and `on_order_denied` now set sticky entry failure for the current entry before existing terminal handling; rejection observation mode remains separate.

RED observed for missing serializer and missing rejection failure; GREEN: 2 added tests using real NT OrderFactory/Cache with exact canonical callbacks and local event inputs, plus AST receipt-call check. Canonical suite 95 passed; full Python 164 passed in 14.58s; compileall/diff check exit 0. These are Local receipt/callback tests, not full 2-/3-symbol lifecycle or venue proof. App blob `24c9bc3eae5d02f586038183b47be3880f96e808`, tests blob `05bdde29ecfba4fe15c6c9b0ffdf77097c2a3114`. No NT/Rust/wheel/network/orders change in this slice. Step2 remains IN_PROGRESS; next field is actual per-symbol fill/no-fill outcome with failures kept distinct.

## Provenance

- Base HEAD: `6de5fa69465243cdd25b210da7c458f74d6c5344`
- Worktree: intentionally uncommitted; Step 1 files and audit documents preserved.
- Current final local verification hashes are recorded from the actual worktree after the rebuilt PyO3 alias: `lattice_py.so` SHA-256 `901ef5ee882fe99d8646fb3bba615fe5b8965a6de35a28ffb8abf467d82e5d9b`.
- Owner: Rust `lattice-runtime::lifecycle::CanonicalLifecycleRouter` via PyO3 `lattice_py.CanonicalLifecycleRouter`; NT Cache/Portfolio remain authoritative for orders, fills, positions, and exposure.
- Canonical caller: `app/lattice_live.py:run_order_lifecycle`, one NT `LiveNode` and one `BoundedOrderLifecycleStrategy`.
- Current edited-file hashes: `app/lattice_live.py` `9834b5b7788538c6f938d56406d8b9d46b2a628b`; `crates/lattice-runtime/src/lifecycle.rs` `8b0124d39c2ef9a733067f259124495c26f53af5`; `crates/lattice-py/src/lib.rs` `f4a7e7c0406e351677309e51622aa2c7d51ffb71`; `tests/test_canonical_entrypoint.py` `6e45717f744bf820dbd364b14545aa7a8a78b310`.

## Implemented and verified

- Explicit unique symbol scope, native Rust instrument/order/strategy routing, sticky account entry blocking, symbol-independent terminal admission, retained cleanup routes, and one canonical execution node wiring remain in place from Step 1.
- DataTester on the canonical execution node receives the complete explicit instrument list.
- Symbol-scoped timers, socket reconnect state, callback routing, and native cache/portfolio references are retained.
- Partial entry fills now retain the entry timeout until the native cached order is actually closed; Decimal/Quantity comparison is normalized.
- No remote zero state is inferred from empty cache records, `LiveNode.is_running`, or missing reconciliation reports.
- Native `nautilus-live` source check with `RUSTUP_TOOLCHAIN=1.98.0`, canonical `runtime/nt-source-p9/target`, and one build job passed with exit 0.

## Implemented locally in this pass

- Removed the pre-import multi-symbol-only gate; every order scope now performs the native capability check before signed metadata, node construction, or venue work.
- Added cycle-aware native Rust registration (`register_cycle`) and typed `route_info` while preserving the legacy `(symbol, role)` route contract. SOURCE/API ONLY: current canonical app still uses `router.register` and `router.route`; cycle-aware callback wiring and late-cycle isolation are not complete.
- Added strict native aggregate target coverage: exact configured symbol-set equality, duplicate/missing target rejection, and sticky account-block fail-closed behavior.
- Replaced broad `cancel_all_orders(instrument)` in the canonical strategy stop path with strategy-owned cache order filtering.
- Kept flatten timeout armed until the cached flatten order is terminal; completion/reset now waits for terminal flatten state and normalizes Decimal quantity comparison.
- `_finish` now records cleanup intent, cancels only the owned live entry, requests reduce-only residual flatten after entry terminal, and does not shut down sibling contexts directly. Multi-symbol post-run evidence is emitted per symbol and remains blocked when native provenance is unavailable.
- Removed all `symbols[0]` lifecycle receipt/native-status indexing.


The pinned NT `LiveNode` API exposes no successful mass-reconciliation acknowledgement or independent remote open-order/position readback provenance to the Python canonical caller. Native raw topics exist (`reconciliation.raw.OrderStatusReport`, `reconciliation.raw.FillReport`, and `reconciliation.raw.PositionStatusReport`), but an all-zero mass status emits no report messages and has no completion marker. Startup can continue after `generate_mass_status` returns `Ok(None)`, and the available node surface only exposes `is_running`; therefore raw-topic silence, `remote_reconciliation_exercised`, or an empty cache cannot prove fresh reconciliation. The existing Binance PyO3 facade exposes instrument status and position-risk caps, but not the required open-orders/positions readback contract. Adding guessed REST calls, a second order owner, fabricated receipts, or a bypass runner is prohibited.

For every multi-symbol request, `run_order_lifecycle` now returns `BLOCKED_MULTISYMBOL_NATIVE_READBACK_PROVENANCE`, `testnet=NOT_RUN`, `orders_submitted=0`, and explicit `remote_zero_inferred=false`. The prior `BLOCKED_MULTISYMBOL_STEP2_TERMINAL_AGGREGATION` placeholder is removed, but Step 2 is not claimed complete and the order gate remains closed.

## Delayed review deleg_2b7112df: current-source disposition

Reviewed against the current four worktree hashes above. The child reviewed an older app (`9210658b7acef8221d79a0dcb40d17c5c01cb110`); no review PASS or callback-race test result is inferred from its report.

- STILL OPEN: `_route_event` uses `router.route` (app:1617); order submissions use `router.register` (1826, 1951, 2162). Native cycle API presence does not prove caller wiring. `_reset_for_next_cycle` clears order references; late-cycle isolation needs behavioral validation.
- PARTIALLY FIXED: `_finish` (2220) now waits for entry/flatten closure and `cleanup_verified`, rather than marking terminal immediately. However `cleanup_verified` is only initialized false, with no completion assignment/callback. It cancels max-runtime while cleanup remains incomplete; bounded drain completion is unproven.
- PARTIALLY FIXED: partial flatten retains its timeout until closed (2032). Flatten cancellation only assigns failure (2069); expiry still goes through `_entry_terminal` (2077); max-runtime has no outstanding-flatten drain branch (2183).
- STILL OPEN: `_submit_flatten` (2139) gates on sticky `flatten_submitted` and sizes from total entry fills (2144), rather than native residual/outstanding leaves. Cycle reset follows fill totals and closed flatten order (2032), without an explicit native position-closed gate.
- STILL OPEN: rejected/denied entry callbacks record rejection fields (2079, 2096), but do not set lifecycle failure before `_entry_terminal`. NO_FILL classifier caller (2531) does not include accepted-entry/rejection evidence. Rejection must not become successful maker no-fill.
- FIXED IN CURRENT SOURCE: Decimal comparisons now use `entry_qty.as_decimal()`; old multi-symbol Step2 placeholder and `symbols[0]` are removed; stop cancels only strategy-owned cache orders.
- STILL BLOCKED: complete per-symbol native readback before successful stop, receipt consumption, remote freshness/coverage, and independent terminal-zero proof.

Required behavioral acceptance includes late previous-cycle fills, sibling-preserving bounded drain, partial/canceled/expired flatten residual handling, native position closure before reset, rejected/denied entry classification, and fresh exact-scope readback before stop. Existing green local suite does not establish these callback cases. Step2 remains IN_PROGRESS/BLOCKED; Step3 and Testnet2/Testnet3 remain pending.

## Five report fields

1. Local quality: focused canonical suite `91 passed`; full Python suite `160 passed in 15.41s`; Rust `lattice-runtime` tests `11 passed`; native `nautilus-live` source check passed; rebuilt `lattice_py.so` was loaded and its SHA-256 was verified as `901ef5ee882fe99d8646fb3bba615fe5b8965a6de35a28ffb8abf467d82e5d9b`.
2. Canonical lifecycle state: multi-symbol order lifecycle remains blocked before signed metadata, node construction, venue requests, and credentials use; single-symbol compatibility path includes the partial-fill timeout and cleanup-intent changes.
3. Remote terminal state: not observed; no Testnet/network execution occurred.
4. Cohort completeness: not proven; raw reconciliation topics cannot prove an all-zero batch, and the native receipt/readback contract is not loaded into the canonical NT wheel and caller.
5. Strategy/economic evidence and production readiness: none; production remains `NOT_READY`.

## Commands and results

- `.venv-nt-wheel/bin/pytest -q tests/test_canonical_entrypoint.py` -> `91 passed`.
- `.venv-nt-wheel/bin/pytest -q` -> `160 passed in 15.41s`.
- `cargo test --offline -p lattice-runtime` -> `11 passed` (2 lifecycle, 9 runtime-universe/admission).
- `RUSTUP_TOOLCHAIN=1.98.0 CARGO_TARGET_DIR=runtime/nt-source-p9/target CARGO_BUILD_JOBS=1 cargo check -p nautilus-live --lib --features python` -> exit 0.
- `CARGO_TARGET_DIR=target RUSTUP_TOOLCHAIN=1.98.0 CARGO_BUILD_JOBS=1 cargo build --release -p lattice-py --locked` -> exit 0; loaded alias hash verified above.
- `.venv-nt-wheel/bin/python -m compileall -q app tests`, `git diff --check`, and vendor diff check -> pass.
- No network/order-enabled invocation occurred.

- Native child `deleg_7436168d` has finished its vendor source draft: `LiveNodeHandle.reconciliation_receipts()` is implemented in source. Reported `cargo check -p nautilus-live --lib --features python` passed; focused detached-snapshot test timed out during compilation, so no native unit-test PASS is established. No wheel build/install/import proof exists. Current vendor blobs: node/mod `4223a018bce3df38ff96962aded9a46396c5f35f`, node/state `f5117013dcafe7b5f3c48f444991fc7b75439434`, python/node `dc21f441476a054ebf01195ed7c4fa12563aa219`, Binance execution `ca7c5efcb67a04508e0408bec3446c25915ac7c2`; vendor diff check exit 0.
- Native receipt draft still sets `coverage_complete=false`; configured expected instruments do not prove adapter query coverage. `received_at_ns` uses `mass_status.ts_init()` (node/mod:909), not actual receive time after await. Receipt is written before reconciliation and has no demonstrated reconciliation-completion result. Orders count is aggregate, not a complete per-target map. These remain source/schema blockers before canonical caller and wheel integration.
- Confirmed source fix: Binance regular/algo open-order conversion now propagates errors with `?` (execution:1148,1185). This is source evidence only; no adapter test or runtime venue proof is claimed. The app checks capability before network use but still does not consume exact native readback facts into terminal coordination.
- The canonical `_finish` drain coordinator still needs a native cache/readback completion callback before calling `router.finish` for residual exposure; no live/Testnet claim is made.
- No network, Testnet, credentials, mock runner, temporary runner, or order-enabled execution was performed.
