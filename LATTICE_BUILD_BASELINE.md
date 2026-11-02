# LATTICE Build Baseline

## Current NT identity wire promotion (2026-10-28)

Supersedes the previous NT hash below. NT wheel built once (119m39s) after Sandbox exposed missing shared Cache identity pre-resolution wire. Installed with uv into `.venv-nt-wheel`; fresh NT extension hash `3fb71f86b004c22b6ba659b7edaf5c9abd0706511b5b29ab9eecd50ec6eb75ad`, wheel hash `81f65ced82f2467247acfd60a10a81009919d2e77ce4921a41051a5b1b0fafd3`; archive member matches loaded extension. Actual shared Cache `terminal_identity_ready()` exercised. Lattice release unchanged, total builds NT=1/Lattice=1. Current installed full Python: 2106 passed, 1 skipped, 437 subtests, exit0 (`kappa-installed-final-python.log`). First Sandbox failed before submissions, managed stop locally clean; this is not lifecycle PASS. The configured Redis regression initial 180s timeout happened during test-target compilation; resume is separately recorded, not another wheel build.

## Current κ native-owner installation (2026-10-28)

This section supersedes earlier installation hashes below. Canonical Lattice `target/release/lattice_py.so` SHA256 `99015fba087bb1222718931251bdf564099e5b2bae2f86dbe405a102231d9047`; one coordinated release build (55.50s), atomic alias promotion, fresh-import proof `runtime/evidence/kappa-fresh-import.json`. NT source unchanged and no wheel rebuilt/reinstalled; loaded canonical NT SHA256 `5f9ded6c1af045abb1d26619a55cd0e6962c25427a9d2468645aa7ecab2965e1`.

MMRS `OrderIntensityEstimator` is the sole κ estimator, relative-distance→bps normalization and κ/standard-error conversion back; native bounds unchanged. Exposure ledger is measurement-only. No session receipt/expiry/consumption applies to κ prior. Sandbox configured prior=10000, provenance `APPROVED_PRIOR_UNCALIBRATED_BORROWED`; fresh fit acceptance and TTL are separate. Native workspace excluding PyO3: 521 passed, 0 failed (`kappa-rust-full.log`, exit0). Loaded prior→fit→TTL fallback and identity binding tests passed; these are explicitly local fixtures, not venue calibration. Full Python/current Sandbox results are separately recorded under `runtime/evidence/kappa-*`; no runtime PASS is implied by this installation record.

## Cancel diagnostics current local promotion

See `docs/CANCEL-DIAGNOSTICS-LOCAL-PROMOTION.md` and `runtime/evidence/cancel-diag-native-frozen.json`. Canonical Lattice alias SHA256 `f72f59f587c466e88ab3533a4af38bda025a3e6ae189175ecfcb7f9b2026807b`; one release build/atomic installation this continuation, NT unchanged. Full Python 1896 passed / 437 subtests, native workspace excluding PyO3 495 passed. These are local gates, not Sandbox/Production acceptance. Earlier sections below remain historical.

## Live-parameter native promotion — construction only

- Frozen inputs: `runtime/evidence/live-parameters-frozen-inputs.json` (226 inputs).
- Lattice release production build attempt 1: exit 0, 2m02s; `runtime/evidence/live-parameters-native-build-1.log`.
- Canonical Lattice loaded path: `/root/lattice-native-integration/target/release/lattice_py.so`.
- Loaded Lattice SHA256: `9cdfae1edb575eb56dea96997c0b1e37ef347681d3d8cdc3099273a3cd99f618`.
- Fresh import uses canonical `PYTHONPATH=target/release:.`; native artifact not pip/wheel installed. Import without project path intentionally cannot resolve lattice_py.
- NT unchanged: loaded SHA256 `1329cb4af36f074f20354581096c8ff60c65180e99b64998e95b8a3ba27a4d12`; no NT wheel build or installation.
- Source/API and loaded binding verification present. Resume complete native owner regression: adapter/runtime 420, PyO3 Rust harness 6, MMRS library 634 plus affected AdaptiveSpread integration 6, SIM 10 passed, zero failed/ignored (1076 total). Final complete Python run: **1786 passed / 425 subtests, exit 0**, `runtime/evidence/live-parameters-resume-full-final.log` (249.33s). Earlier run 2: 1784 passed before two added retired-override rejection cases; not accumulated. No runtime acceptance or calibration claim.
- Resume fixed two Python-only production seams: combined maker halt + missing kappa now retains only an exact existing close after position/captured-intent/native reduction checks; observer hot-add no longer requires/injects retired per-symbol quote overrides. No native production source or artifact changed. No new close geometry without kappa.
- Current config cold start is `Unconfigured` (empty `live_parameters`, no prior), not FITTED_VALID. Isolated configured no-prior probe is `Warmup`; zero-fill identifiability is `NOT_IDENTIFIABLE_ZERO_FILLS`. No current live-runtime snapshot. Evidence: `runtime/evidence/live-parameters-resume-kappa-audit.json`.
- Original `cargo test --release --workspace` failed linking the extension-module test harness (Python symbols). Adapter/runtime full suite reran with `--exclude lattice-py`; all 6 PyO3 Rust unit tests separately built by `cargo rustc --release -p lattice-py --tests -- -C link-arg=-lpython3.12` and executed. This test-only link flag does not modify the loaded extension or its packaging contract.
- No new trading runtime started. Missing kappa blocks new GLFT close geometry; existing close/cancel management and stop remain, not falsely promoted as full cold-close support.


## Current caller validation — readiness and lifecycle repair (2026-10-25)

### Post-run stale-refresh correction (Python caller only)

- `sandbox-convergence-10min.log` at 489b8e7 preserves fail-closed exit 1, TSM quote age 5007143315ns. Exact last TSM ts_init lag ~3.25ms; quote silence rather than proven CPU backlog. Run reached ~595s before managed cleanup; no restarted 600-second validation is claimed.
- Root cause in error classification: strict readiness denial of stale peer with resting orders raised permanent ValueError, upgrading an ordinary cancellable market-data refresh to global protection/driver failure. Changed only quote_stale exposed cut to existing QuoteRefreshPending: entire cut denied, no stale scope omission, no freshness relaxation, no headroom credit. Existing native timer withdraws desired/cancels and retains reservations until terminal; new admission awaits fresh authoritative quote. Other malformed/unready fact errors remain permanent.
- Final post-repair full regression: **1641 passed, 425 subtests passed in 205.32s, exit 0** (`runtime/evidence/convergence-stale-refresh-full.log`). This does not repair the failed runtime or prove post-fix continuous operation. Original 600-second window expired while diagnosing/testing; no timer reset or second full 10-minute run was performed.
- RED frozen old caller reproduced exact ValueError; new focused actual caller cohort 87 passed and unsent-group/fresh-resume test passed. Native source/artifact unchanged. Full rerun tracked separately in convergence-stale-refresh-full.log.

### Construction native promotion (local only)

- Final installed-runtime full regression: **1639 passed, 425 subtests passed in 207.57s, exit 0**, `runtime/evidence/convergence-final2-full.log`. Earlier `convergence-construction-full.log` and `convergence-final-full.log` retain fixture failures and are not promoted. This is construction/local verification, not observed passive convergence or Sandbox acceptance.

- Single incremental Lattice build: `runtime/evidence/convergence-native-build.log`, exit 0; canonical alias refreshed by `tools/build_native_incremental.sh lattice` and fresh-interpreter policy API probe passed (`PASSIVE_CLOSE_POLICY_VERSION=1`). No NT wheel rebuilt/reinstalled.
- Loaded Lattice `target/release/lattice_py.so` SHA256 `8ac26b304f83bfcab2dfe358111b383948c83bcbc47ba90a89deda232f325491`; loaded NT `_libnautilus` remains SHA256 `1329cb4af36f074f20354581096c8ff60c65180e99b64998e95b8a3ba27a4d12`.
- Frozen Lattice native source manifest: `runtime/evidence/convergence-frozen-lattice-inputs.json` (75 inputs). Installed API/hash proof: `runtime/evidence/convergence-installed-artifacts.json`. Native owner cohort `convergence-native-final.log`: 69 passed; loaded owner/caller post-build cohort: 28 passed / 3 subtests. Full regression and canonical Sandbox remain separately gated; this promotion does not imply either passed.
- CLOSE final admission now receives actual limit `execution_price` for venue floors; risk valuation remains row mark. Native close cut exposes single-leg and combined net scenarios; native slot boundary rejects missing CLOSE leg/policy and OPENING leg contamination. Caller reprice consumes actual cached commitment leaves and expected native policy, not original order quantity or an implicit policy literal.

- Pre-remediation caller checkpoint: `7fac35e05769e728dca39f6682679ac783ffc872`; complete local regression **1626 passed, 422 subtests passed, exit 0** (`runtime/evidence/readiness-boundary-cut-full.log`). This is not current-head Sandbox acceptance.
- `5d52a98b0be0dbc356d95f57d1f8a974caaa0682` binds the validated Sandbox backend through session-local configuration rather than module globals; full regression 1625 passed / 422 subtests (`runtime/evidence/sandbox-backend-binding-final-full.log`).
- `7fac35e` refreshes the single readiness/admission clock cut after heavy/native preparation; strict nonnegative age and 5s freshness remain unchanged. It repairs a source timing gap, not a proven historical negative-age root cause.
- Attribution correction: `sandbox-20tradfi-e940ae7.log` declares receipt code revision `575bfbda2b240065349e88be06c966c16af2745b`; `sandbox-20tradfi-4d7788e.log` declares `d746df5ea6dbc5cf2794aea5302b77c972961be9`. Filenames are labels, receipt revision is recorded metadata, and exact loaded Python bytes require a startup source snapshot; none are silently substituted for one another. The original logs remain unchanged.
- Current operator request supersedes the historical 10800-second scope below: 20 selected symbols / simulated 10000 USDT / 600 seconds, gated on completion of construction, frozen policy/source/artifacts, installation verification and full regression. No run is claimed by this metadata update.

- Historical exercised local caller regression: `cf7c7ee1812a4c93dea4005f1da636f5675d5343`, **1624 passed, 422 subtests passed, exit 0**, `runtime/evidence/sandbox-risk-acceptance-full.log`. Native desired withdrawal is now enforced at the risk-locked driver entry; Sandbox acceptance also rejects risk-lock and driver-failure states. Earlier `e940ae7` regression remains historical evidence.
- Native installation is unchanged from the commission promotion below: NT `ecf616dce143c33b0010f2a6b7d68538dab48975`, loaded extension SHA256 `1329cb4af36f074f20354581096c8ff60c65180e99b64998e95b8a3ba27a4d12`; Lattice alias SHA256 `ca5039816632dc9139831c3464a3269518727f81d7c70fe10c78ab41d10dd6a1`. All 75 frozen Lattice native input hashes and 3071 frozen NT input hashes matched at verification. No native rebuild was required by these Python caller changes.
- Repairs retain native admission and proven-undispatched abort ownership, endpoint recovery, exact passive-close role/identity, shutdown fences, and event-driven native markout resolution. Session policy validation and native exact-level queue lookup remove measured conversion/revalidation overhead without changing quote thresholds.
- Authorized Sandbox scope is now configured: 20 TradFi instruments, simulated starting balance 10000 USDT, internal bound 10800 seconds. Earlier statements that operator scope/balance/duration are missing are historical and superseded.
- Runs through `9edf675` remain **FAIL_CLOSED**, including fill/managed-cleanup observations. A clean NT Sandbox Cache does not upgrade them to lifecycle acceptance or independent remote proof. Original raw logs remain immutable. Reconciliation: `runtime/evidence/readiness-lifecycle-failure-reconciliation-e940ae7.json`.
- Runs `e940ae7`, `575bfbd`, `4679db1`, and `2a70ba7` are finalized **FAIL_CLOSED**, not acceptance. `4679db1`/`2a70ba7` observed positive GOOGL quote ages 5027336587ns/5002362031ns, exceeding the unchanged 5s bound; negative-age reentrancy is not established as the cause. Native SIM 1s markout samples were observed separately; passive-close fills/gross convergence remain unproven. Canonical run `4d7788e` terminated with exit `1` and receipt `FAIL_CLOSED_SANDBOX_ORDER_LIFECYCLE`: `1426` submitted orders, clean managed stop, but repeated AAPLUSDT exposure readiness failure (`quote_age_ns=5003006029`), `all_symbols_terminal_aggregation=false`, `independent_remote_readback=false`, and order gate `CLOSED`. No 3-hour lifecycle PASS is claimed. `cf7c7ee` changes acceptance only.
- Production `trading_enabled=false`; strict native account-cut proofs, approved commission freshness policy and authenticated Production evidence remain unresolved. No Production switch or quarantine change.

## Current verified installation — commission owner wheel promotion (2026-10-24)

- NT revision `ecf616dce143c33b0010f2a6b7d68538dab48975`; frozen NT input manifest unchanged. Canonical resumed incremental build exited 0; release reported 95m27s. Earlier interruption is retained in the separate build log, not reported as a successful build.
- Installed into `.venv-nt-wheel` with `uv pip install --no-deps --reinstall`. Fresh interpreter loaded `nautilus_trader._libnautilus` from canonical site-packages. An initial probe used a nonexistent legacy import path; corrected probe enumerated the actual loaded extension and verified its bytes against the wheel.
- Wheel SHA256 `94b603e1ce138f35e548c30272dbfd74ea061ce9f262105f5725fba13763b9c5`.
- Loaded `_libnautilus.cpython-312-x86_64-linux-gnu.so` SHA256 `1329cb4af36f074f20354581096c8ff60c65180e99b64998e95b8a3ba27a4d12`; exact wheel member match.
- Loaded `BinanceInstrumentProviderConfig(commission_max_age_ns=123)` getter returned 123. Probe value is an interface test, not an approved Production freshness policy.
- New-wheel complete Python regression: **1588 passed, 422 subtests passed, exit 0**; `runtime/evidence/commission-new-wheel-full.log`. The five earlier keyword failures remain failed historical runs and are superseded only by this new execution.
- Evidence: `commission-nt-wheel-resumed.log`, `commission-installed-artifact.json`, `commission-frozen-nt-inputs.json` under `runtime/evidence/`.
- Local artifact promotion only. No authenticated live fee query, Sandbox lifecycle or Production readiness PASS. Strict account-cut proof and equity-time alignment remain blocked. Sandbox symbols, simulated equity and bounded duration still require operator input. Production switches/quarantine unchanged.

## Historical verified installation — NT budget wheel promotion (2026-10-24)

- Frozen NT source revision: `6eab9f930f0a3a9ce44e9b8a711e13f8dcc46b96`; frozen input manifest matches current source. Build exited 0, release finished in 126m39s. This supersedes RUNNING/UNINSTALLED below.
- Installed with `uv pip install --python .venv-nt-wheel/bin/python --no-deps --reinstall` from `runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`.
- Wheel SHA256: `593218c7fbc3d0df5cb29997cedbdd83ed632d988bba1144ae9a551faa0994cb`.
- Fresh canonical interpreter loaded `.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`, SHA256 `ddca2bac82dd04fb9b92a81b1c267bffc2346c5c2e8f4d8386bdf1a0016b9c2e`, equal to wheel member. Verified `BinanceInstrumentProviderConfig(query_commission_rates=True)` and `Cache.position_id`.
- Existing Lattice alias still imports and exposes passive-close planner with close commitments.
- Complete Python regression against newly installed NT: 1392 passed, 422 subtests passed, exit 0; `runtime/evidence/final-close-new-nt-full.log`.
- Local artifact promotion only. No Sandbox lifecycle or Production approval. Funding callback missing `_observe_funding_page`, account-fee provenance, formal cut completeness, and other recorded runtime acceptance gaps remain unresolved.

## Historical verified installation — passive close construction (2026-10-24)

- Lattice release build exited 0 in 1m41s; frozen source inputs verified unchanged before atomic alias installation.
- Loaded `target/release/lattice_py.so` equals `liblattice_py.so`, SHA256 `ca5039816632dc9139831c3464a3269518727f81d7c70fe10c78ab41d10dd6a1`.
- Fresh canonical interpreter confirms passive close planning, close capacity, close batch admission, opening admission with close scenarios, purpose-aware QuoteSlots and independent volatility lookback.
- NT loaded extension remains SHA256 `2167d1b0c64528ac76408312533cae4bd73b0a714b3463ce6537621f8c76cda9`. The next frozen NT build is RUNNING, not installed and not claimed PASS. NT source revision `6eab9f930f0a3a9ce44e9b8a711e13f8dcc46b96`.
- Build/source evidence: `runtime/evidence/final-close-{lattice-build,frozen-lattice-inputs.json,frozen-nt-inputs.json,nt-build.log}` (exact filenames in evidence directory).
- Local native owner regression: 339 passed, zero failed. Loaded Python full regression: 1389 passed, 422 subtests passed, exit 0 (`runtime/evidence/final-close-acceptance-python.log`). This is local evidence, not a Sandbox lifecycle PASS.
- No new canonical multi-symbol Sandbox run: user-supplied set, budget and time boundary have not been received. Prior Sandbox receipts are historical and do not satisfy the corrected 1s condition.
- Production disabled, quarantine unchanged. Authenticated account-fee provenance and formal completeness proofs remain blockers; enabling a provider query is not authenticated fee evidence.

## Historical verified installation — requote remediation resume

This section supersedes historical loaded-artifact identities below, not historical runtime receipts.

- Parent HEAD: `05dc6405055fec9f858197ace28c2f611f38ab74` plus dirty worktree; no committed baseline claimed.
- Canonical interpreter: `.venv-nt-wheel/bin/python`.
- NT wheel installed with `uv pip --no-deps --reinstall`; build exited 0 after 115m44s. Wheel SHA256 `b45c9c3c46fb900b52d46dd315a9f076acf11c868f7675c299968ce6e9e4489c`.
- Imported NT native: `.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`, SHA256 `87a40058e3a08eeacf3e71b47f21753e2149871026ddf1a6219e012bf93a8c53`; matches wheel native bytes. `load_binance_rate_limits` import verified.
- Lattice build/import: `target/release/lattice_py.so` SHA256 `d3014d916f01a487269cb3f7b760502a1a50b75551491752d6dfe2cb2aa48f88`; canonical alias equals `liblattice_py.so`. `record_requote_decision`, `requote_decision`, `commands_batch` verified present in a fresh interpreter.
- Build logs: `runtime/evidence/requote-nt-build.log`, `runtime/evidence/requote-lattice-resumed-build.log`.
- Subsequent frozen NT batch-cancel/initial-limits fix build completed with exit 0 (`87m 58s`) in `runtime/evidence/requote-nt-frozen-cancel-budget-build.log`; installed using canonical `uv pip --no-deps --reinstall`.
- Current NT wheel SHA256 `491a169c3db93daddb795bdcb5615376c10760928a8b2e81e3f8689c08aa72ce`; imported native SHA256 `2167d1b0c64528ac76408312533cae4bd73b0a714b3463ce6537621f8c76cda9`, verified equal to native bytes in the wheel. The NT identities earlier in this section are superseded installation history. Exact paths are recorded in `runtime/evidence/requote-frozen-nt-installed.json`. Frozen native source hashes were independently rechecked before installation.
- Current boundary: local build/import only; no new Sandbox lifecycle PASS, no Production authorization. Prior Sandbox24 evidence remains historical and unchanged.


## Sandbox construction artifact promotion (2026-10-23)

- Evidence boundary: Sandbox construction only, not Production readiness.
- Canonical venv: `.venv-nt-wheel`; NT target unchanged: `runtime/nt-source-p9/target`.
- NT wheel rebuilt/repackaged/installed: `runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl` SHA256 `4111a62bed9455b52f03f1449c8fb8f87faf2a3f6e2e2b9432bc3f9dfe8c5b20`.
- Loaded NT native SHA256 `e8c161c84b89d5762bc8b213b66b4b25132b5e49952dd7a64f79ff07c7f43b8a`.
- Binance facade four exports independently imported and present in `__all__`: `BinanceFuturesFundingIncomePage`, `BinanceFuturesFundingIncomeRow`, `load_binance_financing_facts`, `load_binance_funding_income`.
- Lattice imported alias `target/release/lattice_py.so` SHA256 `513f826b71737b39d099298a7c59030dc18600ad0421df2d3e46ace5255a3790`.
- New L2/OFI/VPIN wire exercised in Sandbox22/23; second MakerEconomics/MakerClose modules then deleted and rebuilt. Final Sandbox24 log SHA256 `beb292cff37504f13338ab1ae1e11911a5a505d44d9fcea6f3648672eb8a2a23`, exit 0, PASS_SANDBOX_ORDER_LIFECYCLE; 96 submits,95 maker accepted, maker/reduce-only fill1.63 each.
- Source state: existing parent HEAD `05dc6405055fec9f858197ace28c2f611f38ab74` plus uncommitted worktree. This promotion does not claim that HEAD alone contains these changes.
- Exact artifacts: `runtime/evidence/sandbox-construction/artifacts.json`; full retained event segments: `runtime/evidence/sandbox-construction/event-stream-manifest.json`; startup: `SANDBOX_START.md`.


Baseline status: `ACTIVE`

## Current Lattice exact replacement artifact

- `target/release/lattice_py.so` and `liblattice_py.so` SHA256 `be0ce663c06583baed23067088e6f32c38102adbea2582ef7f9eda9b1234afd1`; build log `runtime/evidence/lattice-exact-replacement-build.log`.
- Native `maker_batch_risk::replacement_projection` validates slot/generation/native ID; desired planning excludes only verified replaced identities. Actual Cache/reservations remain intact until terminal and final dispatch revalidates complete live exposure.
- Native TargetInventory allows a stable neutral center to retain normal two-sided pending, while direction transitions and outstanding closes preserve flatten gates.
- Canonical command timer observes shutdown latch; observation sink failure schedules existing managed-stop. Sandbox remains bounded at 1800 seconds; no price, fee, VPIN or risk thresholds changed.
- Artifact/API and unit evidence only. Same-run fill/SIM/nonempty recovery acceptance remains pending; Production disabled/readiness DEFERRED.

## Current installed checkpoint API artifact

- Parent HEAD `05dc6405055fec9f858197ace28c2f611f38ab74`; NT vendor HEAD `fd0497a61800361870cd35b024ae262320da6a1f`; dirty working-tree source was included. These revisions alone do not identify all build inputs.
- Build: `tools/build_native_incremental.sh nt`, existing canonical target/profile/features, release completed in 120m09s. Log: `runtime/evidence/nt-canonical-checkpoint-build.log`.
- Installed wheel: `runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`; SHA256 `22bf7264e70a8475818f2c60788b7e8f49feee4f72f77037278bc1bbce4e9337`.
- Actual loaded extension: `.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`; SHA256 `e8c161c84b89d5762bc8b213b66b4b25132b5e49952dd7a64f79ff07c7f43b8a`.
- Installed using `uv pip --python .venv-nt-wheel/bin/python`; fresh import confirms Cache request/poll protection checkpoint and checkpoint-read APIs callable.
- Full installed regression and bounded canonical Sandbox lifecycle remain in progress. This is artifact/API evidence only; Production trading stays disabled, readiness DEFERRED. Historical promotions below are retained.

## Historical M1a local current revision promotion

- Status: `M1A_LOCAL_CURRENT_REVISION_PASS`; local scope only. Production NOT_READY; quarantine NOT_GRANTED; zero venue requests; remote UNKNOWN preserved.
- Exercised parent: `3a4741d9cdb163584a38be89ff73728f446476c9`; vendor: `6c913ef07430376acf2f78512e6ea95b22b4e525`.
- Installed wheel: `/root/lattice-native-integration/runtime/nt-source-p9/dist-m1a-local-pass-complete/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`; SHA256 `7d2932bf73ad1b3a6d98e4327ab918595817b785fff2fbd09d5a2cd6cbd80129`.
- Actual native path: `/root/lattice-native-integration/.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`; SHA256 `1122b58739a9441372edf2471bf31d28e17dc398f3eda57776857d9456ab3f26`.
- Full native HTTP126 passed/0 failed/exit0, child1 actually executed, native Cache2 passed, loaded HTTP loopback exit0, installed caller1349 passed/241 subtests/exit0.
- Build completed119m17s; signal interruption lost original process handle, final successful cargo/maturin log plus produced archive, unchanged15 frozen inputs, installed native hash and actual HTTP behavior verified independently. No invented recovered exit code.
- Approved packaging features unchanged: extension-module, high-precision, mimalloc, redis, tracing-bridge; unique target retained.
- Receipt: `evidence/M1A-Local-Current-Revision.json`. Earlier observations below are historical and do not identify the newly installed artifact.


## Current four-contract local artifact observation — 2026-10-20 (M1a NOT CLOSED)

- Installed NT extension SHA256 `8a8aef088477ef6d3cb29d68f74f6d41e574e8d2d06dc93ab028297c3138e30d`, canonical `.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`. Cache.financing_baseline_cut_json imported successfully; absent baseline fails closed. Complete facade wheel at `runtime/nt-source-p9/dist-m1a-complete/`. Raw maturin wheel missed Python facades; first import failed, matching source facade repackaging repaired it.
- Lattice alias SHA256 `8850298f2b86476255abc9078204461b30a3b21e98a948ff91872243c396af4e`, completed history API loaded and tested.
- New NT loaded full regression1345passed241subtests; post-review caller1349passed241subtests. These do not prove latest HTTP fixes loaded.
- Latest HTTP source is ahead of installed artifact: scoped shared transport, pending marker, local response latch before persistence, bounded provider quota after reserved budget admission. Final Binance test-target check exit0; budget harness9passed, transport4passed. Incremental wheel currently building, `/root/lattice-m1a-http-p1-wheel.log`; bounded verifier installs/checks on completion and writes `runtime/m1a-http-p1-promotion.json`. Until result read back, latest HTTP wheel installation UNPROVEN.
- Production remains trading_enabled=false; persisted historical quarantine NOT_GRANTED, no venue calls or real opening in this refactor. Earlier recovery/promotions below remain historical observations, not current imported hashes.

## Historical recovery observation — 2026-10-20 (M1a NOT CLOSED)

- Actual imported NT extension SHA256 `9cb2cb03318a73b232a95d4a46c0305cb18512a8ad38b5e2e06ea40038b88571`; no NT wheel rebuilt/reinstalled during this recovery. Earlier promotion records below are historical, not current hashes.
- Lattice actual alias `target/release/lattice_py.so` SHA256 `e93b9abcd347f4bf180783f38a86f40aaf1a16e567537d1877ebfeedce64ee38`; incremental release build exited 0, begin_dispatch/abort_undispatched loaded.
- 25 tracked NT source files exactly match `/root/lattice-financing-publication-source-hashes.json`; four additional source files preserved separately. Source-manifest equality does not prove every semantic path exercised.
- Canonical read-only preflight exited 0. Order-enabled recovery run exited 1 after HTTP 429 quarantine; zero submitted orders, remote terminal UNKNOWN. See `docs/M1A-DYNAMIC-WIRING-CURRENT.md`. Production NOT_READY.

## Historical promotion — exact JSON bracket contract (M1a NOT CLOSED)

- NT complete wheel `dist-financing-json-contract-complete` SHA256 `b13b34cc709ac3559b7653768eb1a7e9e43ed381c22101fad6534599aabdfba8`.
- Actual canonical NT extension SHA256 `3cb62cad5f44bed63cf889a681f24cedc4a96a4e69058f542efa82de11b5877b`.
- Production original execution AccountState published; 1854 discovery rows retained60, bracket symbols30, regular/algo orders0; payload stabletrue atomicfalse. PRE_ENTRY76.082976ms, terminal65.892073ms, bounded shutdowntrue. No order submitted. Receipt `/root/lattice-m1a-json-contract-production-receipt.json`.
- Financing admission remains false: reservation/capital/final consumer wiring incomplete; this is native readback capability PASS only. Prior artifacts/evidence preserved. Native1039passed loaded4passed.

## Current Loaded Promotion — financing supplement (M1a NOT CLOSED)

- Installed complete wheel `dist-financing-supplement-complete` SHA256 `ae5103247b3fd3516d9cfa1d25363cb4461fb10f430d8307c4ab9d811928d478`.
- Actual canonical NT extension SHA256 `b756f907f04407b3905e1fd9b77ab16292b1aa6db5496e75a2fc17f00e2dbb05`.
- Production original execution owner returned algo orders0, positionRisk1854 rows and leverage brackets1064 symbols. Account before/after differs; admission remains false.
- Canonical run FAILED_CLOSED: pre-entry proof exceeded fixed5s window and shutdown exceeded bounded timeout; no orders submitted. Preserve /root/lattice-m1a-supplement-production.log and receipt. No acceptance promotion. Installed regression1342passed266subtests.
- Prior artifacts preserved, no rollback; Lattice loaded artifact remains unchanged, latest adapter margin/identity source edits NOT loaded.

## Current Loaded Promotion — financing native request spans

- NT complete wheel dist-financing-request-spans-complete SHA256 `0a8167f37cfec8cc33618dd2cb28a8150bcce9179ca6bc85d7ec70e9d1404a3e`.
- Actual canonical NT extension SHA256 `e33144cd655eced91b9fcaea5db34c16600defa1263a9833ba03a0258d09fb26`.
- Same Execution Owner account-before/regular-openorders/account-after original await spans observed Production; atomicfalse, stabletrue, regular-openorders0. admission_readyfalse; entire M1a NOT_CLOSED. docs/M1A-REQUEST-SPANS-PRODUCTION.md.
- Native tests1039passed; installed Python1342passed266subtests. Prior artifacts/evidence retained. Lattice unchanged20a3d3c2278351b4d0c2966ddb48cb1b0091b0478f9229b16ef0a618e300eb60.

## Current Loaded Promotion — AccountState financing payload

- NT complete wheel dist-accountstate-financing-complete SHA256 `cd44f607a4590a0bd7a8203b5c801de58af40c2db7a23abaa1cbd684d3e6db5c`.
- Actual canonical loaded NT extension SHA256 `37232d31a725084ea8b292668658b67fb14e6f99b16f2eec811d40cae034a9f3`.
- Same native execution AccountState raw payload/source observed in actual Production read-only run,1854position rows11assets, orders0. Entire financing provenance still INCOMPLETE, M1a PARTIAL; docs/M1A-ACCOUNTSTATE-LOADED-PRODUCTION.md.
- Full installed regression1342passed266subtests; prior wheel/evidence retained. Process-shared quarantine draft included, not hostwide persistence acceptance. Source provenance current dirty vendor not HEAD-only; source delta retained separately.
- Lattice loaded SHA256 remains20a3d3c2278351b4d0c2966ddb48cb1b0091b0478f9229b16ef0a618e300eb60.

## Current Loaded Promotion — exact entry-fee allocation

- Lattice alias SHA256 `20a3d3c2278351b4d0c2966ddb48cb1b0091b0478f9229b16ef0a618e300eb60`.
- Same economics owner exact entry-order/trade fee coverage and checked prospective allocation; funding remains Unavailable, not guessed. Official Cargo291 passed; release build exit0 and atomic alias installation; current Python1342 passed/266subtests. No Production runtime acceptance.
- NT installed hash remains92e48d502b8c9fe861349343f3b56a92fefa427d2c207e84c91bed2f13dffb6d. New process-shared quarantine draft not loaded/tested; compile check deliberately stopped as disk fell to638MiB, no disk cleanup of canonical targets/artifacts.
- Source is current worktree plus original dirty baseline; final release provenance still incomplete. Promotion only identifies what is loaded, not M0–M8 closure.

## Current Loaded Promotion — native funding custom page

- NT wheel `/root/lattice-native-integration/runtime/nt-source-p9/dist-funding-custom-complete/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl` SHA256 `32d92212dc8ec66e4768b214103c93538844c1ef4aa6d70c1c8db0f5f26c9b9f`.
- Installed NT extension SHA256 `92e48d502b8c9fe861349343f3b56a92fefa427d2c207e84c91bed2f13dffb6d`; actual canonical .venv-nt-wheel import read back, prior wheels preserved.
- Corrected Binance Python-feature tests1034 passed/0 failed. Mixed build exit0 after62m51; same-source wrappers+RECORD completed without recompilation.
- Isolated candidate full1334/266 subtests, custom loaded/validation/caller9 passed; canonical installed focused12 passed, subsequent full1336/266 subtests. No live funding/account/venue lifecycle evidence.
- Native original DataClient HTTP route and canonical historical-data ingestion now available. Shared quarantine, financing and external flow safety still block public query/order activation.
- Lattice hash remains completed-price promotion below. Vendor provenance is HEAD plus dirty manifest, NOT HEAD-only.

## Current Loaded Promotion — completed-price wire (supersedes Lattice hash below)

- Lattice alias SHA256 `0252dc48fe19cd48da45366fbe06fbf8bc686b4dc40628fbde0720ef52a7ed94`; source90e0d16 plus existing dirty baseline.
- Frozen release build exit0, atomic install; full Python1333 passed/266 subtests; official Rust282 passed. Completed-price native observer exact and per-symbol isolated; automatic bars/volatility/target not yet wired.
- Production authorization is now explicit, but safety prerequisites remain unresolved; no signed remote request or orders performed, config trading_enabledfalse preserved.
- NT custom funding route source draft compiling separately, NOT installed; NT hash remains previous promotion.

## Current Loaded Promotion — quality refactor (supersedes Lattice hash below)

- Lattice alias `target/release/lattice_py.so` SHA256 `ec8c4f37901cfaabe70c218d1fb7dce7ad869e7635990a9234e4f1cab3301bad`.
- Built once after library lint refactor; atomic alias replacement and full loaded Python1330 passed/266 subtests. Official Rust279 passed. Strict three-package library clippy exit0 (vendor dependency warnings remain); strict all-targets remains blocked by source-including integration-test dead_code.
- Source revision `9a5064a` includes lint changes; pre-existing dirty maker_slots retirement API remains part of actual build and is NOT wholly committed. A partial-index staging attempt refused because retirement_snapshot is absent in index; no unrelated source was silently staged.
- NT wheel/extension hashes unchanged. No Production access/orders or readiness promotion.

## Current Loaded Promotion — 2026-10-16 (supersedes hashes below)

- Installed wheel: `/root/lattice-native-integration/runtime/nt-source-p9/dist-candidate-complete/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`
- Wheel SHA256: `f798e0d841bec6d8fd94dcdd5f3be4c3e8b5557326004a372ff56819a515c86a`
- NT loaded extension SHA256: `c2a3272b02f9d94db4b8cbdaf4b9b8a0b044d824b6ed88d0b5ea39f63d4d82a1` (248982408 bytes).
- Source NT HEAD: `8650f203c0d7af7357aef8c1b2f016a7d4be27a6` plus preserved dirty vendor patches; HEAD alone is NOT complete provenance.
- Lattice loaded `target/release/lattice_py.so` SHA256: `f487a3d593749d6844baa18c99dbd129b1c25c636b7451b0d94af5072ced2c4f`.
- Same canonical target/venv/profile retained. Previous wheel under dist-canonical retained as historical artifact, not currently installed.
- Maturin extension-only candidate required same-source Python wrappers; `tools/package_nt_candidate.py` reconstructs RECORD. No native rebuild was needed for this packaging repair.
- Candidate full Python:1272 passed/266 subtests. Canonical installed import path verified; Cache/funding/shared-close/fence focused7 passed.
- Native Cache generation/snapshot and private shared-close mapping probe now loaded. These are local capability evidence, NOT remote lifecycle authorization.
- Orders remain disabled; Production readiness DEFERRED. Historical entries below are preserved, not current hashes.


## Unique Runtime And Build Identity

- Unique virtualenv: `/root/lattice-native-integration/.venv-nt-wheel`
- Unique NT target cache: `/root/lattice-native-integration/runtime/nt-source-p9/target`
- Unique NT wheel: `/root/lattice-native-integration/runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`
- Unique NT loaded `.so`: `/root/lattice-native-integration/.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`
- Required Lattice project target, not an NT target: `/root/lattice-native-integration/target`
- PYO3_PYTHON: `/root/lattice-native-integration/.venv-nt-wheel/bin/python`

## Source Revisions

- Unique NT source revision: `8650f203c0d7af7357aef8c1b2f016a7d4be27a6`
- Unique MMRS source revision: `36899f3e910997400bc95c3a8f3606776c002fbe`
- Unique SIM source revision: `ca9fe4c1dd0b14587e0658ad23d41b7ba836d447`

## Native Capability State

- `emit_status_changes` current source value: `true` on canonical Binance Futures connect and refresh paths
- `load_binance_instrument_statuses` compiled into loaded runtime: `YES`
- `load_binance_position_risk_max_notionals` compiled into loaded runtime: `YES`
- Loaded runtime module: `nautilus_trader._libnautilus`
- Loaded runtime status/risk APIs: verified available from `/root/lattice-native-integration/.venv-nt-wheel`

## Build Profile

- `RUSTUP_TOOLCHAIN=1.98.0`
- `CARGO_BUILD_JOBS=1`
- `UV_CONCURRENT_BUILDS=1`
- `CARGO_PROFILE_RELEASE_LTO=thin`
- `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16`
- `CARGO_PROFILE_RELEASE_OPT_LEVEL=2`
- Packaging entrypoint: `/root/lattice-native-integration/vendor/nautilus-trader/python/pyproject.toml`
- Packaging module name: `nautilus_trader._libnautilus`
- Packaging source root: `/root/lattice-native-integration/vendor/nautilus-trader/python`
- Compiled source cache retained: `YES`

## Verification Boundary

- Loaded `nautilus_trader`: `PASS`
- Loaded `nautilus_trader._libnautilus`: `PASS`
- Loaded `load_binance_instrument_statuses`: `PASS`
- Loaded `load_binance_position_risk_max_notionals`: `PASS`
- Orders enabled: `NO`
- Testnet: `NOT_RUN`
- Production: `NOT_READY`

## Baseline Artifacts

- Wheel SHA-256: `d6342001f3e2baa4ec33df193e47e7be3a1429fb159b8e6ba842499c81c538c8`
- Loaded `.so` SHA-256: `b8f963592c276e76ccc1ff94631d116295d0d49f14dfff83c60becc4515fe395`
- Loaded `.so` size: `248802184` bytes

## Baseline Date And Parent Revision

- Baseline date: `2026-10-13 09:04:39 +0800`
- Baseline corresponding parent HEAD: `069209c2640587b57cb56146cee28f3379731c6f`

## Cleanup Boundary

Removed after explicit user authorization for choice A:

- old `/root/lattice-native-integration/vendor/nautilus-trader/target`
- old direct-crate wheel directory `/root/lattice-native-integration/runtime/nt-source-p9/dist`
- old direct-crate build log `/root/lattice-native-integration/runtime/nt-source-p9/logs/maturin-recovery-20261005.log`
- noncanonical project virtualenv `/root/lattice-native-integration/.venv`
- noncanonical vendor packaging virtualenv `/root/lattice-native-integration/vendor/nautilus-trader/python/.venv`

Retained intentionally:

- `/root/lattice-native-integration/runtime/nt-source-p9/target`
- `/root/lattice-native-integration/runtime/nt-source-p9/dist-canonical`
- `/root/lattice-native-integration/.venv-nt-wheel`
- `/root/lattice-native-integration/target` for the Lattice PyO3 artifact `lattice_py.so`
- vendor source, config, evidence, checkpoint, handoff, and project memory

Do not compile outside this baseline. Do not replace the loaded wheel or target cache without updating this file and re-running the import/hash verification.

## Native Readback Capability Update

- Canonical loaded source: `8380258e20` (full revision in capability receipt).
- `LiveNodeHandle.reconciliation_receipts`: callable, detached snapshot verified.
- `LiveNodeHandle.entry_preflight_receipts`: callable, detached snapshot verified.
- ETHUSDT/SOLUSDT signed PRE_ENTRY and TERMINAL clean: `PASS_TESTNET_NATIVE_READBACK_CAPABILITY`, exit 0, zero orders.
- Order-enabled E2E: `NOT_RUN`; depends on bounded termination and on_stop flatten guarantees.
- Build profile/features preserved; packaging uses the prior full-package manifest under `runtime/readback-capability-20261009/packaging`.
- Formal provenance: `evidence/NT-Native-Readback-Capability-20261009.json`.

## Redis Persistence Activation 2026-10-10

Current loaded revision is `493eda07fdb37b250c2801b13575362555f14338`. Active wheel/native hashes above reflect this build. Redis version 1 full Currency payload, strict legacy migration, registry-first loading and Python native add_currency are loaded. Queries tests 14 passed; project tests 250 passed. Two fresh canonical read-only Testnet starts: exit 0, empty stderr, zero orders, independent terminal readback clean. All 1011 metadata keys present; 531 complete currency records remain after both starts. Production and tasks 5/6 NOT_RUN. Receipt: `evidence/Redis-Native-Persistence-20261010.json`. Prior activation sections below are historical.

## PRE_ENTRY refresh activation 2026-10-09

Current loaded source: `4578d5f7da8cc2041a893599f7159c469aeee791`; wheel/native paths and hashes above supersede the historical baseline below its original date. Full packaging profile preserved. API real-handle call passes. Fresh read-only refresh and independent terminal readback exit 0. One order-enabled observation exits 1 with zero submissions: ETH generation mismatch (expected 1, observed 2), SOL refreshed proof re-expired (5160.026372 ms). Both-symbol entry remains BLOCKED. No retry, config edit, Redis change, or target rollback. Receipt: `evidence/PRE-ENTRY-Refresh-Loaded-Observation-20261009.json`.

## Verified scope-rebind update

Native revision `90541bbfda8a5239e36ca0efad63e86346e9d2e7`; exact loaded `membership_scope_rebind_version() == 1`. One wheel build exit0. Prior document revision/hash were stale versus actually loaded564f106; historical identity differences retained in runtime/native-rebind/artifact-before.json. Packaging for this build used tools/build_native_incremental.sh with runtime/readback-capability-20261009/packaging, preserving existing feature set. Authorized debug cache removed; release retained. This is artifact/API verification, not full lifecycle PASS.

## Retirement generation owner commit activation

Current loaded source: `8650f203c0d7af7357aef8c1b2f016a7d4be27a6`. Unified wheel build exit 0; install and exact native/wheel hash match verified. Native node suite 332 passed, adapter futures 250 passed. Fresh canonical signed 31-symbol preflight exit 0, remote zero verified. Hot membership and cold recovery results remain pending until their final receipts; Production readiness DEFERRED. Historical activation sections above do not identify this loaded revision. Parent source checkpoint: `2ae9c6f`.


## Continuous Sandbox native promotion — 2026-10-27

NT wheel build attempt 1 completed exit 0; canonical installation verified in a fresh interpreter.
NT native: `/root/lattice-native-integration/.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`
SHA-256: `5f9ded6c1af045abb1d26619a55cd0e6962c25427a9d2468645aa7ecab2965e1` (matches wheel member).
Wheel SHA-256: `1e93a84c54ea87674bbab862bae05076d117775747f236ac179dc1b08e9023f6`.
Lattice release build attempt 1 completed exit 0; canonical alias verified in a fresh interpreter.
Lattice native: `/root/lattice-native-integration/target/release/lattice_py.so`
SHA-256: `2e703f8f06fc0a96c82587bf2ae57e457cac65f67188166e3d73a8b026904471`.
Installed regression and launch gates remain separate; this promotion alone is not Sandbox lifecycle PASS.


## Corrected architecture current installed boundary

NT source `d5f246e52013d158915890652919bea8a93d34fb`, corrected NT wheel build 2 installed; native SHA256 `045603002907f4348b166b8a8c2454059c5415be5a9804b7448f7c28537d9fd1`.
Lattice includes MMRS variance correction `fa3cd0c61baa2f69b39e8927572cfea67d9211e9`; native SHA256 `d5e40b7197289603c558ea3a8c7d020efc346b6ea705e9904052ae2dc34a9fdd`.
These are the installed artifacts, NOT the current dirty NT source. The bounded Cache book projection and timer/data fairness changes are SOURCE ONLY, unbuilt/uninstalled.
Latest runtime2 had 20 positive quote counters but incomplete prepare. No runtime acceptance promotion. Production DEFERRED.
