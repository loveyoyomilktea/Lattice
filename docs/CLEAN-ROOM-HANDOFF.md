# Clean-Room Handoff

## Current update: P10 local preparation (2026-10-06)

The latest exercised operations code is `7be1805c751f361309837227fec462a64719686c`.
Its additive receipt is `evidence/P10-Local-Release-Ops-Preparation-20261006.json`;
supporting manifests are under `evidence/p10-local-20261006/`. Resolve the later
metadata revision with `git log -1 --format=%H -- evidence/P10-Local-Release-Ops-Preparation-20261006.json`.
Older recovery sections below remain historical and do not describe current HEAD.

Local result: Python 145/145, Rust 23/23, project fmt/clippy/release build,
compileall, receipt/self-containment checks, and candidate unit syntax all exit 0.
`app/lattice_live.py --run-data-only --ops-state-dir` exercised the existing NT
LiveNode boundary offline and exited 0 with orders=0, network=false, STOPPED health.
Stale-heartbeat fault injection made the local watchdog persist BLOCKED and exit 1;
the canonical startup then refused with `OPS_KILL_SWITCH_BLOCKED`, exit 1, orders=0.
Loaded-config binding, single-state ownership, malformed expiry and I/O-stop
contracts are regression-tested. Fake-node tests are explicitly local only.

Source candidate archive includes 113 tracked project files and 70 historical
formal receipts at the exercised code revision, with per-file SHA-256. Source-slot
A -> B -> A was verified by readback of every file after each atomic switch.
This does not exercise service or runtime binary rollback. Runtime hashes identify
the canonical loaded alias separately from the fresh unactivated Cargo output.
Three default-off systemd files in `deploy/systemd/` were syntax-checked; none
were installed or enabled. Local incidents and metrics are file outputs; external
alert delivery and graceful service-manager teardown are NOT_VERIFIED.

Formal phase stays P8 and formal P10 stays PENDING. The authority-plan P9 Fresh
bounded Testnet / repository P9 Parameter calibration conflict is retained.
P8 runtime fill/position-close attribution and P9 stability remain incomplete.
No Testnet/Production network request or order occurred in this preparation.
No Git remote exists; local/remote equality and full release baseline remain
NOT_VERIFIED. Production remains NOT_READY; account/IAM/egress, deployment,
alerts, production canary and separate authorization remain external gates.
Independent ops rereview passed at its reviewed snapshot; release independent
review timed out and is recorded INCOMPLETE, not PASS. Parent integrity tests and
source rollback rehearsal passed. See `docs/P10-LOCAL-OPERATIONS.md` for limits.

## Historical recovery summary

```text
project_root=/root/lattice-native-integration
HEAD=final handoff commit; verify with git rev-parse HEAD
exercised_code_revision=acc5d3d27410da97355c04519cb335127ab9c158
evidence_revision=1e85d86 (P8 NT LiveNode callback evidence metadata commit; exercised code remains acc5d3d27410da97355c04519cb335127ab9c158)
worktree=P8_LAYERED_ATTRIBUTION_CURRENT_CODE_EVIDENCE_VENDOR_NT_PINNED_CLEAN_WHEEL_RUNTIME_ONLY
vendor_nt_diagnostics=REMOVED_IN_P0; pinned source clean; no source artifact loaded
active_task=P8_paper_shadow_attribution
next_task=P8_paper_shadow_nt_orderfilled_positionclosed_event_cohort
source_revisions=NT:9a34c92e8db532a0f463a76c0d65580ea8a4881a; MMRS:36899f3e910997400bc95c3a8f3606776c002fbe; SIM:ca9fe4c1dd0b14587e0658ad23d41b7ba836d447
current_evidence_class=WIRED_WITH_DATA_DEPENDENCY; fresh bounded canonical order lifecycle observed post-only no-fill; OrderFilled/PositionClosed cohort remains unobserved; order gate CLOSED
nt_runtime=CANONICAL_PROJECT_LOCAL_WHEEL:nautilus-trader==2.0.0rc4; APIs status/risk max-notional verified
order_gate=CLOSED
```

## Recovery update: P8 deterministic local event cohort

- Exercised code revision: `70190049e5e5b95c2bf42e730a787d5ff61fc3d2`; additive receipt: `evidence/P8-Paper-Shadow-Attribution-20261006-runtime-cohort-final.json`; raw output: `evidence/raw/P8-Paper-Shadow-Attribution-20261006-runtime-cohort-final.out`.
- The existing canonical `--run-paper-shadow-attribution` entrypoint supports an explicit local-only `runtime.attribution_event_cohort=true` mode. It sends deterministic NT-shaped QuoteTick, OrderFilled, and PositionClosed payloads through the existing `lattice_py.vendor_sim_attribution_bridge`; Python performs orchestration only and reads attribution values from the bridge snapshot.
- Runtime cohort predicates: 3 local QuoteTick updates, 2 local OrderFilled updates, 1 local PositionClosed event, commission events `0.10 USDT` and `0.05 USDT`, realized PnL `1.25 USDT`, maker deviation `-0.5`, flatten deviation `1.0`. All seven attribution field statuses are `WIRED`.
- Evidence boundary is deliberately split: `canonical_local_event_cohort_*_exercised=true`, while `canonical_nt_*_runtime_exercised=false`. This is deterministic local NT-shaped fixture evidence, not NT LiveNode callback delivery, not Paper/Shadow market-data evidence, not Testnet, and not Production.
- Safety remains unchanged: `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, `order_gate=CLOSED`, Production `NOT_READY`.

## Recovery update: P8 layered attribution owner convergence

- Final exercised code revision: `31aae3c90b7c6ccb9506560ee197e62bec7453d4`; final receipt: `evidence/P8-Paper-Shadow-Attribution-20261006-layered-final.json`; raw output: `evidence/raw/P8-Paper-Shadow-Attribution-20261006-layered-final.out`.
- P8 status is `WIRED_WITH_LAYERED_OWNERS`, with canonical runner and receipt exit code `0`. The historical `BLOCKED_NATIVE_ATTRIBUTION_FIELDS` receipts remain unchanged and are superseded history only.
- Owner layers are explicit in one canonical receipt: `markout_series`, `spread_capture`, and `adverse_selection` are `SIM`; `fee` is `NT_RAW_FIELD (OrderFilled.commission)`; `realized_net` is `NT_RAW_FIELD (Position.realized_pnl)`; and `execution_deviation` is `NT_DERIVED_OBSERVATION (OrderFilled.last_px - QuoteTick midpoint)`, split into maker-entry and flatten observations.
- The Rust/PyO3 bridge routes QuoteTick, OrderFilled, and PositionClosed through one typed `SimAttributionBridge`. Rust regression evidence covers both `MAKER_ENTRY` and `FLATTEN` deviation samples, raw commission preservation, raw realized PnL preservation, and SIM markout horizons.
- The canonical local probe exercised the typed QuoteTick path but had no fill or position-close event. Therefore fee, realized net, maker execution deviation, and flatten execution deviation are explicitly `NOT_APPLICABLE_NO_FILL`; no zero or replacement formula is used.
- SIM owner gaps for fee, execution deviation, and realized net remain diagnostic (`sim_owner_gaps`) and do not block the layered owner status. No Python attribution formula or temporary runner was added.
- Final local gates: Python `74 passed`; Rust workspace/all-targets passed; project-crate fmt/clippy passed; compileall and diff checks passed; canonical `lattice_py` release artifact imported from `target/release/lattice_py.so` with SHA-256 `8f457f019264dfce0743636d8da02a3f5494a3f522d3f4ef5d9da8ee2324fce6`; receipt validator passed.
- Evidence remains Local only: `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, `order_gate=CLOSED`, and Production `NOT_READY`. The next bounded dependency is a canonical Paper/Shadow runtime fill/position event cohort.

## Boundaries

- Old Lattice project is a read-only archive and is not a runtime input.
- No credentials are present in this project.
- The old Testnet credential must be revoked/rotated before any new Testnet run.
- Production is not configured and is not evaluated.
- No strategy, quote, risk, lifecycle, or order implementation has been migrated.
- Local source identity does not prove native caller wiring.

## Current source facts

- NT: fresh clone, pinned revision, LGPL-3.0-only metadata and license file verified; P3 local DataClient/LiveNode/DataTester builder path is proven at current revision.
- MMRS: fresh clone, pinned revision, MIT metadata and license file verified.
- SIM: fresh clone, pinned revision, Cargo workspace MIT metadata; no standalone LICENSE file in the pinned tree. Treat legal status as unverified until resolved.

## P4 RuntimeUniverse/admission boundary

- Rust owner: `crates/lattice-runtime/src/lib.rs`.
- PyO3 wire: `crates/lattice-py/src/lib.rs`, export `runtime_universe_admission`.
- Canonical caller: `app/lattice_live.py --run-data-only` before NT LiveNode construction.
- Current receipt: `evidence/P4-runtime-universe-admission-20261001.json`.
- Local contract: unknown, duplicate, draining, and foreign state fail closed; two-symbol admission succeeds; orders remain zero.
- This is local runtime/admission evidence only. Testnet, orders, and Production remain unrun/not ready.
## V1 native default quote owner

- Pinned MMRS A&S owner: `strategy::avellaneda_stoikov::calculate_optimal_quotes`.
- Current Rust adapter/PyO3/canonical research caller is proven locally.
- GLFT remains explicit default-off; it is not selected or promoted.
- Receipt: `evidence/V1-native-default-as-quote-owner-20261001.json`.
- Boundary: local quote-owner parity only; no real-data Paper, Testnet, orders, profitability, or Production.

## V2 native OBI owner

- Pinned MMRS owner: `strategy::adaptive_spread::AdaptiveSpreadCalculator::calculate_orderbook_imbalance`.
- Rust adapter: `crates/lattice-adapter::vendor_orderbook_imbalance`; PyO3 export: `vendor_orderbook_imbalance_py`.
- Canonical local research caller: `app/lattice_live.py --run-obi-research`.
- Receipt: `evidence/V2-native-obi-owner-20261001.json`.
- Vendor total-depth OBI semantics are proven with bid depth 30, ask depth 40, imbalance -1/7 over two levels.
- Boundary: observation-only local owner parity; `default_quote_impact=false`, `orders_submitted=0`, `execution_client=false`, Testnet/Production not run.

## V3 native trade-flow OFI owner

- Pinned MMRS owner: `analytics::order_flow::OrderFlowAnalyzer::get_stats`.
- Rust adapter: `crates/lattice-adapter::vendor_trade_flow_ofi`; PyO3 export: `vendor_trade_flow_ofi_py`.
- Canonical local research caller: `app/lattice_live.py --run-ofi-research`.
- Receipt: `evidence/V3-native-trade-flow-ofi-owner-20261001.json`.
- Aggressor-side trade-volume semantics are proven with buy volume 18, sell volume 5, and imbalance 13/23.
- Boundary: observation-only local owner parity; `default_quote_impact=false`, `orders_submitted=0`, `execution_client=false`, Testnet/Production not run.

## V4 microprice source/API audit

- Pinned MMRS revision `36899f3e910997400bc95c3a8f3606776c002fbe` was audited across its complete 121-file tree.
- No `microprice`, `micro_price`, `weighted_price`, or equivalent weighted-price owner/API exists in `vendor/market-maker-rs/src/**`.
- Ordinary `mid_price` APIs exist, but ordinary best-bid/best-ask midpoint is not microprice and was not promoted.
- Receipt: `evidence/V4-microprice-source-api-audit-20261001.json`.
- Status: `BLOCKED_NATIVE_SOURCE_API`; no local implementation, PyO3 export, canonical caller, or order impact was created.
- V4 remains blocked until a pinned native source/API owner is available. The next independent task is V5.

## V5 scoped SIM orderbook/metrics source boundary

- Pinned SIM revision: `ca9fe4c1dd0b14587e0658ad23d41b7ba836d447`.
- Included source: `orderbook-core` and `metrics-engine`; excluded crates remain `market-maker`, `simulator`, `exchange-feed`, and `stat-arb`.
- Dependency edge verified: `metrics-engine -> ../orderbook-core`.
- Direct manifest tests: orderbook-core `24 passed`, metrics-engine `2 passed`, both exit `0`.
- Source semantics observed: orderbook midpoint/depth/crossing fill/post-only/partial FIFO; metrics markout and spread/inventory/adverse-selection attribution APIs.
- Receipt: `evidence/V5-sim-scoped-orderbook-metrics-20261001.json`.
- Boundary: `PASS_LOCAL_SCOPED_VENDOR_SOURCE`; no current Lattice Rust/PyO3 caller wiring, no Testnet, and no Production evidence.

## V6 native SIM orderbook/attribution caller boundary

- Rust owner wiring: `crates/lattice-adapter::vendor_sim_attribution`.
- PyO3 export: `vendor_sim_attribution_py`.
- Canonical caller: `app/lattice_live.py --run-sim-attribution-research`.
- Pinned owner: `microstructure-sim::{orderbook-core,metrics-engine}` at `ca9fe4c1dd0b14587e0658ad23d41b7ba836d447`.
- Current receipt: `evidence/V6-native-sim-orderbook-attribution-20261001.json`.
- Exercised: crossing fill, post-only rejection, partial fill, FIFO fill, markout, spread-capture and adverse-selection attribution API.
- Boundary: local observation-only caller evidence; `default_quote_impact=false`, `orders_submitted=0`, `execution_client=false`, Testnet/Production not run.

## M1 NT CacheDatabase boundary

- Pinned NT owner/API: `CacheDatabaseFactory` and `CacheDatabaseAdapter` at `crates/common/src/cache/database.rs`.
- Canonical builder API: `LiveNodeBuilder::with_cache_database_factory`.
- Current caller: `app/lattice_live.py --run-cache-database-research` through the existing `run_data_only` `LiveNode.builder` path.
- Factory/config: pinned NT `RedisCacheConfig` plus `CacheConfig`; connection timeout 1 second, response timeout 1 second, retries 0.
- Receipt: `evidence/M1-nt-cache-database-boundary-20261001.json`.
- Status: `WIRED_PARTIAL_LOCAL_CURRENT_REVISION`; factory/config/caller wiring is proven, but no database connection or cache load/save runtime is exercised.
- Boundary: `orders_submitted=0`, `execution_client=false`, Testnet/Production not run. Next task is M2 AdaptiveSpread.

## M2 native AdaptiveSpread owner

- Pinned MMRS owner: `strategy::adaptive_spread::AdaptiveSpreadCalculator::calculate_spread`.
- Rust adapter: `crates/lattice-adapter::vendor_adaptive_spread`; PyO3 export: `vendor_adaptive_spread_py`.
- Canonical local research caller: `app/lattice_live.py --run-adaptive-spread-research`.
- Explicit parameters: base spread `0.002`, max adjustment `2.0`, orderbook sensitivity `1.0`, tradeflow sensitivity `0.0`.
- Semantic result: positive imbalance `0.5` yields bid spread `0.00075` and ask spread `0.0015`.
- Receipt: `evidence/M2-adaptive-spread-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, explicit/default-off observation only; passive default preserved, `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M3 native VPIN owner

- Pinned MMRS owner: `analytics::vpin::VPINCalculator::get_vpin`.
- Rust adapter: `crates/lattice-adapter::vendor_vpin`; PyO3 export: `vendor_vpin_py`.
- Canonical local research caller: `app/lattice_live.py --run-vpin-research`.
- VPIN config: bucket volume `100`, `2` completed buckets, toxicity threshold `0.7`.
- Semantic result: VPIN `1.0`, `toxic=true`, `completed_buckets=2`, `total_trades=2`.
- Receipt: `evidence/M3-vpin-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, observation-only; `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M4 native generic CircuitBreaker owner

- Pinned MMRS owner: `risk::CircuitBreaker` and `CircuitBreakerConfig`.
- Rust adapter: `crates/lattice-adapter::vendor_circuit_breaker`; PyO3 export: `vendor_circuit_breaker_py`.
- Canonical local research caller: `app/lattice_live.py --run-circuit-breaker-research`.
- State semantics exercised: Active allows trading, consecutive-loss trigger halts trading, reset restores Active.
- Receipt: `evidence/M4-circuit-breaker-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, observation-only; generic CircuitBreaker only. `GreeksCircuitBreaker` remains a separate owner and was not conflated.
- `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M5 native DrawdownTracker owner

- Pinned MMRS owner: `risk::DrawdownTracker`.
- Rust adapter: `crates/lattice-adapter::vendor_drawdown_tracker`; PyO3 export: `vendor_drawdown_tracker_py`.
- Canonical local research caller: `app/lattice_live.py --run-drawdown-research`.
- Semantic result: peak updates from `10000` to `11000`, drawdown to `0.2` at equity `8800`, configured limit reached.
- Receipt: `evidence/M5-drawdown-tracker-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, observation-only; `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M6 native PortfolioRiskCalculator owner

- Pinned MMRS owner: `risk::PortfolioRiskCalculator`.
- Rust adapter: `crates/lattice-adapter::vendor_portfolio_risk`; PyO3 export: `vendor_portfolio_risk_py`.
- Canonical local research caller: `app/lattice_live.py --run-portfolio-risk-research`.
- Semantic result: two-asset correlation-aware variance `0.03`, volatility `0.1732050807568877`, parametric VaR `0.28492235784508024`.
- Receipt: `evidence/M6-portfolio-risk-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, observation-only. This does not replace Lattice portfolio budget/admission owner, and does not alter default quotes/orders.
- `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M7 native CorrelationMatrix owner

- Pinned MMRS owner: `risk::CorrelationMatrix`.
- Rust adapter: `crates/lattice-adapter::vendor_correlation_matrix`; PyO3 export: `vendor_correlation_matrix_py`.
- Canonical local research caller: `app/lattice_live.py --run-correlation-matrix-research`.
- Semantic result: validated two-asset matrix with BTC/ETH correlation `0.5`.
- Receipt: `evidence/M7-correlation-matrix-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, correlation observation only; does not replace portfolio budget/admission, `default_quote_impact=false`, zero orders, Testnet/Production not run.

## M8 native MultiUnderlyingManager owner

- Pinned MMRS owner: `multi_underlying::MultiUnderlyingManager` with feature `multi-underlying`.
- Rust adapter: `crates/lattice-adapter::vendor_multi_underlying`; PyO3 export: `vendor_multi_underlying_py`.
- Canonical local research caller: `app/lattice_live.py --run-multi-underlying-research`.
- Unified-risk semantics: two underlyings and two active unified-risk rows.
- Explicit RiskParity semantics: default target weight `600000.0`, RiskParity BTC allocation `666666.6666666666`; native vendor uses inverse vega proxy.
- Receipt: `evidence/M8-multi-underlying-owner-20261001.json`.
- Boundary: `PASS_LOCAL_CURRENT_REVISION`, observation-only. `canonical_admission_caller_wired=false`, `duplicate_live_position_store=false`, NT remains authoritative, zero orders, Testnet/Production not run.

## M9 native PortfolioPosition boundary

- Pinned MMRS owner: `risk::PortfolioPosition`.
- Rust adapter: `crates/lattice-adapter::vendor_portfolio_position`; PyO3 export: `vendor_portfolio_position_py`.
- Canonical local research caller: `app/lattice_live.py --run-portfolio-position-research`.
- Short-lived projection/readback result: BTC `1.5`, ETH `-2.0`, total absolute position `3.5`, net position `-0.5`.
- Receipt: `evidence/M9-portfolio-position-owner-20261001.json`.
- Boundary: `WIRED_PARTIAL_LOCAL_CURRENT_REVISION`; `nt_portfolio_authoritative=false` in this isolated research selector, `live_nt_portfolio_projection_wired=false`, `canonical_admission_caller_wired=false`, `duplicate_live_position_store=false`.
- No live position replacement, admission impact, orders, Testnet, or Production evidence.

- Two configured symbols receive deterministic local `QuoteTick` fixtures through the callback owner.
- Per-instrument `quote_updates`, sequence, history readiness, and callback error state are isolated and verified.
- Receipt: `evidence/P5-nt-data-only-callback-20261001.json`.
- Boundary: local deterministic callback only; no network, real-data Paper, Testnet, orders, or Production.

## Scoped SIM source boundary note
- Vendor evidence: `orderbook-core` 24 tests passed; `metrics-engine` 2 tests passed; `metrics-engine` depends on `orderbook-core`.
- Current-revision re-audit receipt: `evidence/P4-scoped-sim-source-reaudit-20261001.json`.
- Scope status: `PASS_LOCAL_SCOPED_VENDOR_SOURCE`.
- The full SIM tree has no standalone LICENSE file; that broader release/legal issue remains recorded but does not block the explicitly declared two-crate scope.
- Current Lattice Rust/PyO3 canonical caller wiring is not yet proven; source ownership and caller wiring remain separate states.

## M10 native HedgeCalculator owner

- Pinned MMRS owner: `risk::HedgeCalculator`.
- Rust adapter: `crates/lattice-adapter::vendor_hedge_calculator`; PyO3 export: `vendor_hedge_calculator_py`.
- Canonical local research caller: `app/lattice_live.py --run-hedge-calculator-research`.
- Semantic result: BTC/ETH correlation `0.8`, hedge ratio `-0.4`, best hedge asset ETH with ratio `-0.5`, residual risk `0.03`; zero hedge volatility is rejected.
- Receipt: `evidence/M10-hedge-calculator-owner-20261001.json`.
- Boundary: local observation-only owner parity; `default_quote_impact=false`, `orders_submitted=0`, `execution_client=false`, Testnet/Production not run.

## R1 current-head receipt rebind

- Current exercised code revision: `ec9d0c12c8a1e0a89474762a3d2d361d08ae873b`.
- Current receipt: `evidence/R1-current-head-receipt-20261001-203917.json`.
- Fourteen native research flags were rerun through `app/lattice_live.py`; 12 returned `PASS_LOCAL_CURRENT_REVISION` and M1/M9 returned `WIRED_PARTIAL_LOCAL_CURRENT_REVISION`, all with process and receipt exit code `0`.
- P5 reran the canonical `--run-data-only` callback for `BTCUSDT` and `ETHUSDT`; callback errors were `0`, per-instrument state was isolated, `orders_submitted=0`, and `execution_client=false`.
- The historical audit counted `22` prior formal gate receipts, all stale relative to the exercised revision; the historical files remain unchanged and the new receipt is additive.
- NT environment evidence: pinned NT revision `a0400251110653b6d8ae6a9b5b89c4543fa85a2d`, package `2.0.0rc4`, project-local `vendor/nautilus-trader/python`; release artifact hash is recorded in the receipt.
- Local gates passed: 17 targeted Python tests, compileall, Rust workspace tests, project-crate fmt, clippy, self-containment, JSON/receipt checks, and diff check.
- Boundary: historical R1 local receipt only; order gate `CLOSED`; Testnet and Production were not part of that receipt.

## Testnet_ReadOnly bounded signed preflight and native reconciliation

- Current receipt: `evidence/Testnet-ReadOnly-current-20261001.json`.
- Current revision: `32d4263d80c54de5239355dcd430b5ada08261e5`.
- Current canonical caller: `app/lattice_live.py --run-data-only -> NT LiveNode/Data/Execution/reconciliation/readback`.
- Two fresh NT native startup reconciliation cycles completed on Binance Futures TESTNET. Both reported `reconciled=0`, `external=0`, `open=0`, `fills=0`, and `positions=0`.
- Remote position mode was `HEDGE`; canonical NT `OmsType.HEDGING` matched it with no mode mismatch warning.
- NT cache readback and the second fresh native cycle both observed zero open orders and zero open positions. `orders_submitted=0`; bounded shutdown and engine disconnects completed; lifecycle stderr had no errors.
- Status: `PASS_TESTNET_READONLY_NATIVE_RECONCILIATION`; order gate remains `CLOSED`; no order lifecycle, fill, cleanup, profitability, Paper, or Production evidence.

## Legacy L59/L74 boundary

- Legacy L59 (`abs_tol=1e-15`) and L74 (`quote_updates > 0` from script-owned `runtime_quote_state`) were acceptance/state-contract failures in the old `scripts/nt_rc4_formal_testnet_multisymbol.py`.
- They are not NT, MMRS, or SIM native failures and were not migrated into this clean-room project.
- The new project uses NT callback/reconciliation ownership and MMRS native quote ownership; no L59/L74 replacement runner or synthetic state contract exists here.
- Task-matrix classification: `T1=OUT_OF_SCOPE`, `HISTORICAL_AUDIT_ONLY`.

## Testnet order lifecycle attempt

- Receipt: `evidence/Testnet-OrderLifecycle-failed-no-market-quote-20261002.json`.
- Exercised code revision: `83acdf9c034bf1cf879df05cc9ae614fb6ba6cae`; evidence revision: `682ee5138ecf06cfc3af4eb5e26bc31e7db278cd`.
- The actual canonical order-enabled runner connected to Binance Futures TESTNET, read HEDGE mode, completed startup native reconciliation with `open=0`, `fills=0`, `positions=0`, and completed a second fresh native reconciliation with zero open orders and positions.
- The bounded 45-second lifecycle observed `market_quote_updates=0` for `BTCUSDT`; `entry_submitted=false`, `orders_submitted=0`, and no order event was observed. The runner autonomously shut down and the remote terminal state remained clean.
- Status: `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE_NO_MARKET_QUOTE`. This is not a maker no-fill sample and does not prove order, fill, flatten, cleanup, profitability, Paper, or Production behavior. Order gate is restored to `CLOSED`.

## Current read-only callback investigation

- Prior source-editable receipt: `evidence/Testnet-ReadOnly-current-20261002.json`.
- Current wheel-runtime comparison receipt: `evidence/Testnet-ReadOnly-wheel-runtime-20261002.json`.
- Current exercised code revision: `4be6f19cb6628ee9d8219a06bed811d1cf173ba8`.
- NT runtime distribution: prebuilt `nautilus-trader==2.0.0rc4` wheel, loaded from project-local `.venv-nt-wheel`; pinned NT revision remains source/API/provenance audit input only.
- Wheel provenance: `cp312-cp312-manylinux_2_34_x86_64`, native artifact SHA-256 `9c1df59123290dd5f21cef671644ac53396c17c93375b91177fd2713f65a3692`, source-editable artifact comparison SHA-256 `fb64a8ccf94892cb5721c4d181dbf3b998b944fce10f499a5195c9ddbec14b01`.
- Fresh canonical Testnet read-only wheel run exited `0`; native reconciliation and independent readback were clean with zero open orders, zero positions, zero fills, HEDGE mode matched, and zero orders submitted.
- The wheel runtime did not restore callbacks: `live_quote_updates=0`. Internal subscription command/client registration was observed, but venue subscription acknowledgment, `bookTicker` frame, quote parsing, quote event emission, and Strategy callback remain unproven.
- This comparison rules out the source-built NT artifact as the sole proven root cause; do not authorize order lifecycle or classify the prior attempt as a no-fill sample.

## Next action

The read-only soak passed, and the existing canonical order runner was extended with bounded multi-cycle/hold controls. The authorized stability attempt completed two cycles and a 30-second hold with clean readback, but cycle 2 was a partial entry fill (`0.0003`) followed by expiry and actual-quantity flatten. It is `PARTIAL`, not a complete stability PASS. The project config is restored to the default 30-second read-only setting; order gate is `CLOSED`. Reconnect remains unproven. Preserve normal entry post-only maker-only, minimum notional/admission gates, reduce-only taker flatten exception, independent final readback, and fail-closed cleanup. Keep Production `NOT_READY`.

## Recovery update: callback source audit and bounded build

- Recovery session: `20261002_135115_25b7be`; current parent HEAD: `b854c1b62fa590bc832c8219582d981b3eb4c980`.
- A/B/C/D parity remains the latest completed runtime evidence: old Lattice minimal native QuoteTick path produced BTC `66` and ETH `97` callbacks; clean-room Strategy-only, Strategy+DataTester, and full ExecutionClient/reconciliation paths all produced `live_quote_updates=0`. The first divergence is A -> B.
- NT source/API and local integration-test owner chain is present at pinned revision `a0400251110653b6d8ae6a9b5b89c4543fa85a2d`: `Strategy.subscribe_quotes` -> `BinanceFuturesDataClient::subscribe_quotes` -> ref-counted public `@bookTicker` subscription -> handler JSON/BookTicker parse -> `DataEvent::Data(Data::Quote)` -> `LiveNode` data-event dispatch -> `DataEngine::process_data(Data::Quote)` -> Python strategy `on_quote`.
- Vendor focused integration tests locally prove subscription acknowledgment, raw `bookTicker`, parsed `QuoteTick`, and `Data::Quote` delivery using a local WebSocket server. This is source/local evidence only, not Testnet runtime evidence.
- The one authorized bounded diagnostics build used CPython 3.12, Rust `1.98.0`, `CARGO_BUILD_JOBS=1`, thin LTO, 16 codegen units, and an isolated target. The first attempt failed before Rust because the diagnostics venv was absent; the corrected attempt entered Rust compilation but exited `124` at the 600-second bound during dependency compilation. No diagnostics artifact was installed, no wheel was replaced, and no Testnet rerun was performed.
- Current worktree boundary: commit `9aadebcb77a510b6435660e975a7e622bc3574ed` contains only clean-room minimal callback wiring and thin observation logs; vendor NT contains uncommitted diagnostics-only source changes and no loaded runtime artifact. The committed minimal callback receipt is `evidence/Testnet-ReadOnly-callback-minimal-20261002.json` with `live_quote_updates=378`, runner exit `0`, orders `0`, and `execution_client=false`.
- Minimal callback status is `PASS_TESTNET_READONLY_CALLBACK_MINIMAL`, not full reconciliation capability. Full wheel receipt `evidence/Testnet-ReadOnly-wheel-runtime-20261002.json` remains historically bound to code revision `4be6f19cb6628ee9d8219a06bed811d1cf173ba8` and still records full-path `live_quote_updates=0`. Do not merge these evidence classes.
- Historical boundary: native quote refcount is not exposed through the Python API; the earlier minimal/wheel receipts did not independently expose venue acknowledgment, raw bookTicker frame, parser result, or DataEvent emission. The current full canonical receipt proves Strategy callback delivery in the loaded wheel runtime, while those lower transport boundaries remain uninstrumented. Diagnostics build remains `BLOCKED_BUILD_TIMEOUT` and is not retried under this phase.

## Recovery update: full canonical callback observed

- Current code revision: `158d7eff91e5f0ffbe64ed8007208c03a68551ae` (`fix callback timestamp monotonicity receipt`). The fix only corrected the receipt statistic to check per-instrument `QuoteTick.ts_event` monotonicity; it did not change the data, execution, reconciliation, or order path.
- Fresh bounded canonical Testnet read-only run: `.venv-nt-wheel/bin/python app/lattice_live.py --run-data-only --config config/testnet.json`; process exit `0`, main full topology `live_quote_updates=99`, independent second native readback `live_quote_updates=74`, `sequence_monotonic=true`, callback errors `0`.
- Native startup reconciliation and independent readback were clean: `reconciled=0`, `external=0`, `open=0`, `fills=0`, `positions=0`, zero cached open orders, zero cached open positions, HEDGE mode matched, bounded shutdown/disposal completed, and `orders_submitted=0`.
- Current additive receipt: `evidence/Testnet-ReadOnly-current-20261003.json`. It records full `ExecutionClient/reconciliation` callback observation, but keeps venue acknowledgment, raw `bookTicker`, parser, and DataEvent counters as not independently exposed in the loaded prebuilt wheel runtime.
- The prior wheel receipt at `4be6f19` recorded full-path `live_quote_updates=0`; the current `158d7ef` run records full-path callbacks. The earlier minimal receipt remains additive and is not merged with the full-path evidence class.
- Historical boundary: before the current authorization, order lifecycle was `PENDING` and the prior no-market-quote attempt remained fail-closed evidence. The later bounded lifecycle result is recorded separately below; no cleanup, profitability, Paper, or Production capability is promoted by the read-only evidence.
- Vendor NT diagnostics edits remain uncommitted and unloaded at pinned source revision `a0400251110653b6d8ae6a9b5b89c4543fa85a2d`; they are not part of the current exercised artifact.

## Recovery update: bounded order lifecycle PASS

- Current exercised code revision: `198072e77b7732815b9c68b61f15333da702d1bf`; the lifecycle runner used the committed canonical path and the prebuilt NT `2.0.0rc4` wheel.
- Fresh admission: Binance Futures TESTNET public `exchangeInfo`/ticker showed `BTCUSDT=TRADING`, price `85498.00`, `LOT_SIZE.stepSize=0.0001`, `minQty=0.0001`, venue `MIN_NOTIONAL=50`; explicit `entry_qty=0.001` gave `85.49800 USDT`, satisfying venue and project `10 USDT` floors.
- Order lifecycle receipt: `evidence/Testnet-OrderLifecycle-current-20261003.json`. Entry BUY `0.001` was LIMIT/post-only/non-reduce-only, submitted at `85480.10` and filled `0.0010`; native flatten SELL `0.0010` was MARKET/reduce-only with position `BTCUSDT-PERP.BINANCE-LONG`, submitted at `85480.00` and filled `0.0010`.
- Runner result: exit `0`, autonomous shutdown, `Event loop stopped`, all components disposed, stderr empty, `terminal_reason=filled_and_flat`, no lifecycle failure.
- Independent fresh canonical readback: exit `0`, HEDGE mode matched, startup reconciliation `reconciled=0`, `external=0`, `open=0`, `fills=0`, `positions=0`; open orders and positions remained zero, with live callbacks observed and no errors.
- Authorization boundary: this was one explicitly authorized bounded Testnet lifecycle; authorization is consumed and `order_gate=CLOSED`. The previous `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE_NO_MARKET_QUOTE` receipt remains immutable historical evidence.
- Evidence boundary: this proves one filled-and-flat lifecycle only. It does not prove no-fill, partial-fill, long-duration stability, reconnect/recovery, profitability, adverse-selection performance, Paper, or Production.

## Recovery update: read-only long soak PASS

- Current exercised code revision: `aa826279a366b953a6a302a635d7a29bc166b4c9`.
- Fresh bounded full-topology read-only soak used the existing canonical `app/lattice_live.py --run-data-only` with temporary `runtime.max_runtime_secs=120`; the config was restored to `30` immediately after the run.
- Main full `ExecutionClient/reconciliation` node observed `363` live Strategy callbacks over approximately `131.180s`; independent second native readback observed `494` callbacks over approximately `131.145s`. Both process exits were `0`, HEDGE mode matched, reconciliation was clean, cached/open orders and positions were zero, node disposal and event-loop shutdown completed, and stderr was empty.
- Final readback after restoring the default 30-second config exited `0`, observed `130` callbacks, and again reported zero open orders/positions with clean reconciliation.
- NT emitted 560 WARN lines while loading exchangeInfo for non-trading or unsupported instruments; these were classified as metadata skips, not lifecycle errors. No stderr errors occurred and receipt `errors=[]`.
- Current receipt: `evidence/Testnet-ReadOnly-long-soak-20261003.json`.
- Boundary: this is `PASS_TESTNET_READONLY_LONG_SOAK` for full-topology read-only data/execution/reconciliation stability. It does not prove order-enabled long-duration stability, order-stream reconnect/recovery, no-fill/partial-fill cohorts, profitability, Paper, or Production. The existing single filled-and-flat order receipt remains separate evidence.

## Recovery update: order stability partial fill

- Stability runner code revision: `e9a9c3d113da8819dfe5c0a871fbffa50d11b0dc`; evidence review/current metadata revision: `26250b82895764638b0f7e4cdbba7e46ec0dc4f2`.
- Fresh admission passed for `0.001 BTC` at TESTNET BTCUSDT price `85288.00`, venue `MIN_NOTIONAL=50`, step `0.0001`, project floor `10 USDT`, admission notional `85.28800 USDT`.
- One bounded stability attempt used `cycles=2`, `hold_after_flatten_secs=30`, `max_runtime_secs=120`; runner exit `0`, stderr empty, HEDGE mode matched, both cycles reached terminal flat state, hold completed, and independent readback returned zero orders/positions.
- Cycle 1 filled `0.0010` and flattened `0.0010`. Cycle 2 filled only `0.0003`, then entry expired; the runner flattened exactly `0.0003`. Actual order event count was `4`; no residual remote state remained.
- Receipt: `evidence/Testnet-OrderLifecycle-stability-partial-20261003.json`, status `PARTIAL_PASS_TESTNET_ORDER_LIFECYCLE_STABILITY_PARTIAL_FILL`.
- This is valid partial-fill/actual-quantity lifecycle evidence, not a complete full-fill stability cohort. Do not mark `LongDuration_Testnet_Stability_SeparateGate` complete. Order authorization is consumed, order gate is `CLOSED`, reconnect/production remain unproven.

## Recovery update: local partial-entry terminal finalization

- Current code revision: `c876627b53f829f5dc1047ead1e80ce7af0d98f4`.
- Local receipt: `evidence/Local-PartialEntry-TerminalFinalization-20261003.json`.
- RED→GREEN regression covers both terminal Expired/Canceled semantics for configured entry `0.001` with actual fill `0.0008`: before finalization the configured target is not flat; after terminal finalization the target becomes `0.0008`, and actual-quantity flatten/flat evaluation passes.
- Full Python suite: `25 passed`; self-containment and compileall passed. No Testnet or Production request was made for this local fix.
- The prior Testnet stability receipt remains `PARTIAL`; this local fix does not retroactively promote it. Reconnect/recovery remains a separate unproven gate.

## Recovery update: read-only execution-client reconnect PASS

- Current reconnect code revision: `66cca2c48ebd396a1a19b59f3a52fc5bc66a36e7`.
- Canonical read-only runner: `app/lattice_live.py --run-reconnect-readonly`; `trading_enabled=false`, no orders submitted.
- Fresh TESTNET run observed endpoint `binance-futures-market-streams`: `CONNECTED -> DISCONNECTED -> CONNECTED`. NT logged reconnect success, subscription replay, and order-book snapshot rebuild.
- Runner exit `0`, stderr empty, HEDGE mode matched, native reconciliation clean, independent readback clean, zero orders, zero positions, zero fills, and node disposal completed.
- Receipt: `evidence/Testnet-ExecutionClient-Reconnect-ReadOnly-20261003.json`, status `PASS_TESTNET_RECEIPT_ONLY`.
- Capability boundary: API exposed, canonical caller wired, socket state transition observed; `can_trade` permission is not independently exposed in this receipt, unpreloaded injection is unproven, active-position recovery and order lifecycle were not run, and Production remains `NOT_READY`.

## Recovery update: current order stability fail-closed

- Current exercised code revision: `d8c356704c102710e17f01bdb930e84d404d0fdb`.
- Fresh bounded canonical run used the rotated Testnet credentials with `cycles=2`, `hold_after_flatten_secs=30`, `max_runtime_secs=120`, and the existing `app/lattice_live.py --run-order-lifecycle` owner.
- Cycle 1 submitted and filled a `0.0010 BTC` post-only maker entry, then submitted and filled a `0.0010 BTC` native reduce-only flatten. Cycle 2 submitted a `0.001 BTC` post-only maker entry, received no fill, and canceled it.
- Runner exit was `1`, `cycles_completed=1/2`, the hold did not complete, and the receipt is `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE`. This is not a complete no-fill cohort and not a stability PASS.
- Independent fresh canonical read-only readback exited `0`, observed `64` live callbacks, and reported zero open orders, zero open positions, zero fills, clean reconciliation, and empty stderr. The clean readback proves terminal remote state only and does not upgrade the failed order run.
- Receipt: `evidence/Testnet-OrderLifecycle-stability-fail-closed-20261003.json`. The prior full, partial, and reconnect receipts remain unchanged. Config was restored to `trading_enabled=false` with no `order_lifecycle` block; order gate remains `CLOSED` and Production remains `NOT_READY`.

## Recovery update: P0 provenance/source-build cleanup complete

- P0 receipt: `evidence/P0-Provenance-Source-Build-Cleanup-20261003.json`.
- Pinned vendor NT source is clean at `a0400251110653b6d8ae6a9b5b89c4543fa85a2d`; source-built NT target/artifact, `.venv-native`, `.venv-nt-diagnostics`, and unloaded diagnostics source were removed.
- Retained runtime is `.venv-nt-wheel` with `nautilus-trader==2.0.0rc4`; project `target/release/lattice_py.so` was retained and imported successfully.
- Post-clean canonical read-only smoke exited `0`, observed `77` live callbacks, zero open orders, zero open positions, clean independent readback, and no errors. No orders were submitted.
- P0 is `PASS_LOCAL_CURRENT_REVISION`; next phase is `P1_Lifecycle_Classification_Regressions`. The existing order-stability receipt remains `FAIL_CLOSED`; order gate remains `CLOSED` and Production remains `NOT_READY`.

## Recovery update: P1 lifecycle classification regressions complete

- P1 code revision: `1661d2e0ab08a0c6984b9bf4788a4cb4947969bf`.
- Added the canonical `classify_lifecycle_cycle` helper and receipt fields `cycle_classification` / `cycle_classification_exit_code` inside the existing `app/lattice_live.py --run-order-lifecycle` owner.
- RED was observed with four expected `AttributeError` failures before the helper existed. GREEN passed all four cases: `FILLED_AND_FLAT`, `NO_FILL_TERMINAL`, `PARTIAL_FILL_FLAT`, and `FAIL_CLOSED_UNFLAT`.
- Targeted tests: `4 passed`; full Python suite: `30 passed`; no Testnet request or order was made.
- Receipt: `evidence/P1-Lifecycle-Classification-Regressions-20261003.json`, status `PASS_LOCAL_CURRENT_REVISION`, `testnet=NOT_RUN`, `orders_submitted=0`.
- Next phase is P2 full-fill multi-cycle stability. Order gate remains `CLOSED`; latest Testnet stability remains `FAIL_CLOSED`; Production remains `NOT_READY`.

## Recovery update: P2 full-fill multi-cycle stability fail-closed

- Current P2 code revision: `3ffc3f877ba340f30891d8a0b5f41517b4c72c0b`.
- Fresh bounded canonical run used `cycles=2`, `hold_after_flatten_secs=30`, `max_runtime_secs=120`, and the existing `app/lattice_live.py --run-order-lifecycle` owner.
- The first entry was submitted and accepted as post-only maker-only, received zero fill, and reached terminal cancellation. Canonical cycle classification was `NO_FILL_TERMINAL`, but the configured stability gate completed `cycles_completed=0/2` and therefore exited `1` as `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE`.
- Independent fresh canonical read-only readback exited `0`, observed `126` live callbacks, and reported zero open orders, zero open positions, zero fills, clean reconciliation, and empty stderr. This terminal-state evidence does not upgrade the failed full-fill stability gate.
- Receipt: `evidence/P2-Full-Fill-Multi-Cycle-Stability-Fail-Closed-20261003.json`. P2 remains `PENDING`; order gate remains `CLOSED`, and Production remains `NOT_READY`.

## Recovery update: P3 maker no-fill fixture divergence

- P3 code revision: `ebf99c88858b4b88e2052bb95cc6ce3fabf7b77c`.
- Added explicit `order_lifecycle.expected_outcome=NO_FILL` validation and a canonical no-fill outcome classifier inside the existing lifecycle runner. Local targeted tests passed `3`, full suite passed `33`.
- Fresh bounded canonical P3 run used `expected_outcome=NO_FILL`, one cycle, a 20-second entry timeout, and the existing NT ExecutionClient path. The venue filled the post-only maker entry for `0.0010 BTC`; the runner submitted and filled the native reduce-only flatten.
- Receipt classification is `PARTIAL_TESTNET_MAKER_NO_FILL_FIXTURE_DIVERGENCE`, runner exit `2`, not a no-fill PASS. The independent read-only readback exited `0` with `16` callbacks and zero open orders/positions.
- Receipt: `evidence/P3-Maker-No-Fill-Fixture-Divergence-20261003.json`. The configured no-fill outcome was not observed, so P3 remains `PENDING`; P2 remains `FAIL_CLOSED`, order gate remains `CLOSED`, and Production remains `NOT_READY`.

## Recovery update: P2/P3 reclassified as Testnet observations; local mock matrix complete

- The design boundary is corrected: Testnet fill/no-fill outcomes are venue observations, not expected-result tests. P2 full-fill and P3 no-fill expectation receipts remain historical observations and are not used as PASS/FAIL gates for their expected fill branch.
- Deterministic lifecycle verification now runs locally through `app/lattice_live.py::run_mock_lifecycle_observation` and the canonical lifecycle classifier.
- Local mock matrix receipt: `evidence/P1-Local-Mock-Venue-Lifecycle-Matrix-20261003.json`, code revision `f840c7337d9680dcd7faece5f886c3498f69e718`, status `PASS_LOCAL_CURRENT_REVISION`.
- The matrix covers reproducible `FULL_FILL -> flatten -> flat`, `NO_FILL -> cancel -> flat`, and `PARTIAL_FILL -> actual-quantity flatten -> flat` paths. Full Python suite: `36 passed`; no Testnet request was made for the mock matrix.
- P2/P3 remain evidence observations only; order gate remains `CLOSED`. The next active phase is P4 rejection gates, beginning with local deterministic typed-event regressions.

## Recovery update: P4 local rejection gates complete

- P4 code revision: `b89dd3bd4ae64ed8e0638ae6fa54d308373b1b8e`.
- Added deterministic local rejection classification in the existing canonical lifecycle module: unfilled entry rejection terminalizes with no retry/flatten; reduce-only flatten rejection is `FAIL_CLOSED` with no blind retry.
- Targeted rejection tests: `2 passed`; full Python suite: `38 passed`.
- Receipt: `evidence/P4-Local-Rejection-Gates-20261003.json`, status `PASS_LOCAL_CURRENT_REVISION`, Testnet `NOT_RUN`.
- Provider-specific Testnet rejection observation remains pending; no Testnet order was submitted in this P4 local gate. P2/P3 remain observation-only, order gate remains `CLOSED`, and Production remains `NOT_READY`.

## Recovery update: P4 Testnet provider rejection observation complete

- Code revision: `74beffb61e039c12139c6c05bfc6e53262d60665`; canonical runner remains `app/lattice_live.py --run-order-lifecycle` with explicit observation modes.
- `POST_ONLY_CROSS` observation triggered Binance error `-5022`: `Due to the order could not be executed as maker, the Post Only order will be rejected. The order will not be recorded in the order history`. Event format was `order_submitted -> order_rejected`; no fill and no flatten; local/cache/readback state clean.
- `REDUCE_ONLY_NO_POSITION` observation triggered Binance error `-2022`: `ReduceOnly Order is rejected.` Event format was `observation_flatten_submit -> order_submitted -> order_rejected`; after the local fix no normal entry was submitted; local/cache/readback state clean.
- Independent read-only readback for the reduce-only observation exited `0`, observed `86` callbacks, and reported zero open orders, zero open positions, clean terminal state, and no errors.
- Receipt: `evidence/P4-Testnet-Provider-Rejection-Observation-20261003.json`, status `PASS_TESTNET_OBSERVATION_ONLY`. Rejection triggering was observed in both modes but was not an expected-result requirement. Order gate remains `CLOSED`; next phase is P5 multi-instrument isolation.

## Recovery update: P5 multi-instrument isolation complete

- P5 receipt: `evidence/P5-Multi-Instrument-Isolation-20261003.json`, code revision `611559a5d485021e639794b7c18f89859d99be32`.
- Existing canonical `--run-data-only` ran with BTCUSDT and ETHUSDT, `trading_enabled=false`, zero orders, RuntimeUniverse/admission allowed, full ExecutionClient/reconciliation topology, and independent native readback.
- Observed `129` live callbacks, `callback_error_count=0`, `sequence_monotonic=true`, `history_ready=true`, `per_instrument_state_isolated=true`, zero open orders, zero open positions, and clean reconciliation/readback.
- Native instrument IDs and per-instrument callback counts are not independently exposed as top-level receipt fields; this remains explicitly `NOT_EXPOSED`, not guessed.
- P5 is `PASS_TESTNET_READONLY_MULTI_INSTRUMENT_ISOLATION`. Next phase is P6 active-position/trading-stream reconnect; order gate remains `CLOSED` and Production remains `NOT_READY`.

## Recovery update: P6 active-position reconnect contract local PASS, Testnet blocked

- P6 local receipt: `evidence/P6-Local-Active-Position-Reconnect-Contract-20261003.json`, code revision `ed802e51ee038346e8ef9d825cdd04b1ad5be988`.
- Local contract covers active position presence, market-stream `CONNECTED -> DISCONNECTED -> CONNECTED`, trading-stream `CONNECTED -> DISCONNECTED -> CONNECTED`, clean reconciliation, exactly one flatten request, final zero orders/positions, and duplicate-flatten fail-closed behavior.
- Targeted P6 tests: `2 passed`; full Python suite: `44 passed`.
- Current canonical runner exposes only flat market-stream reconnect. Active-position/trading-stream reconnect wiring is not exposed, so no Testnet order run was attempted and P6 Testnet is `BLOCKED` until canonical wiring is added.
- Order gate remains `CLOSED`; P5 remains complete; Production remains `NOT_READY`.

## Recovery update: P6 canonical active-position/trading-stream reconnect PASS

- Canonical wiring code revision: `a51c9c3a6bf627367d4a729532ba74ddd6fa1cf0`; formal receipt: `evidence/P6-Testnet-Active-Position-Reconnect-20261003.json`.
- One bounded canonical Testnet run observed an active NT position from `OrderFilled` and `PositionOpened`.
- Both canonical reconnect endpoints completed `CONNECTED -> DISCONNECTED -> CONNECTED`: `binance-futures-market-streams` and `binance-futures-user-streams`.
- Exactly one reduce-only flatten was submitted after `active_position_reconnect_ready`; entry remained post-only maker-only; independent native readback was clean with zero orders and zero positions; runner exit was `0`.
- The formal receipt preserves corrected submitted-order count `2` (entry plus flatten) separately from diagnostic event count `3`.
- A later current-revision `a0451b1` fresh observation was post-only maker no-fill/cancel with no active position, preserved at `evidence/P6-Testnet-Active-Position-Reconnect-No-Fill-20261003.json`; it did not exercise or downgrade the earlier P6 success.
- P6 is complete. Long-duration multi-cycle stability remains a separate pending gate; order gate remains `CLOSED` and Production remains `NOT_READY`.

## Recovery update: P7 canonical CircuitBreaker permission wiring complete

- Code revision: `b8f22bca09eb71e6833bb8a425450e6b0da66270`; receipt: `evidence/P7-Canonical-Circuit-Breaker-Wiring-20261003.json`.
- Canonical local caller: `app/lattice_live.py --run-circuit-breaker-canonical -> RuntimeUniverse/admission -> lattice_py.vendor_circuit_breaker_py`.
- Native owner: `market_maker_rs::risk::CircuitBreaker`; no duplicate Python/Rust CircuitBreaker state machine was created.
- Verified locally: normal maker permission allowed before trigger, denied after native loss trigger, reduce-only de-risking exception remains allowed, reset restores normal maker permission.
- Safety boundary: `default_quote_impact=false`, `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, `production=NOT_READY`, order gate `CLOSED`.
- P7 is complete. Next task is P8 Paper/Shadow attribution.

## Recovery update: P8 Paper/Shadow attribution blocked at native owner boundary

- Code revision: `175799948c672ac19c4cfecc1ccb65cece25fe92`; receipt: `evidence/P8-Paper-Shadow-Attribution-20261003.json`.
- Canonical local caller: `app/lattice_live.py --run-paper-shadow-attribution -> RuntimeUniverse/admission -> lattice_py.vendor_sim_attribution_py`.
- Available native fields: markout, spread capture, and adverse selection from `microstructure-sim::{orderbook-core,metrics-engine}`.
- Missing native owner/API: fees, maker execution deviation, flatten execution deviation, and realized net. The canonical NT event source -> SIM attribution caller is also not wired.
- No duplicate attribution formulas were added to Lattice. Receipt status is `BLOCKED_NATIVE_ATTRIBUTION_FIELDS`, runner exit `1`, `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, Production `NOT_READY`.
- P8 remains active/blocked; order gate remains `CLOSED`.

## Recovery update: P8 current-head native owner boundary

- Current exercised code revision: `0c62a0b89dc585787f3a194725b63193824c6a05`; additive receipt: `evidence/P8-Paper-Shadow-Attribution-20261006-owner-boundary.json`; raw output: `evidence/raw/P8-Paper-Shadow-Attribution-20261006-owner-boundary.out`.
- The canonical owner audit now returns nonzero `BLOCKED_NATIVE_ATTRIBUTION_FIELDS` (`runner_exit_code=1`) rather than a success-shaped partial receipt. It preserves `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, `order_gate=CLOSED`, and Production `NOT_READY`.
- Pinned SIM `metrics-engine` owns only markout horizons, spread capture, and adverse selection. Its complete locally reachable history has `34` commits and refs only `main`; exact `commission`, `execution_deviation`, `realized_net`, and `slippage` token-history counts are all `0`, and current source counts are all `0`.
- The native typed bridge now keeps NT commission and realized PnL as raw NT fields. It labels `last_px - QuoteTick midpoint` as `NT_DERIVED_OBSERVATION`; it does not call that a SIM execution-deviation owner and does not calculate or expose `realized_net`.
- Canonical NT callback callers for quote/fill/position are source-wired, but this local owner-boundary receipt does not exercise a live callback/fill/position cohort. No Testnet or Paper/Shadow runtime claim was made.
- P8 cannot be promoted with Lattice/Python/Rust replacement formulas. Resolution requires an approved native source/API owner and pin/provenance review, or remains `BLOCKED_NATIVE_ATTRIBUTION_FIELDS`. P9 no-fill/stability evidence remains historical and is not the active task.

## Recovery update: P8 current-revision owner/caller audit remains blocked

- Current code revision: `01efac1fdeb8c8f5efb331b107c84233aada4cf1`; current receipt: `evidence/P8-Paper-Shadow-Attribution-20261004-owner-caller-audit.json`.
- The canonical local mode calls RuntimeUniverse/admission before the native SIM attribution owner; admission was allowed for `BTCUSDT` and all fail-closed state checks remained true.
- Native `metrics-engine` markout horizons `1s`, `5s`, `30s`, and `5min`, plus spread capture and adverse selection, are exposed through the typed Rust/PyO3 wire and exercised by the canonical local mode.
- Owner/caller audit: pinned SIM has no fee, execution-deviation, or realized-net owner/API; pinned NT has `OrderFilled.commission`, `Position.realized_pnl`, and `Position.commissions`; current P8 has no NT event -> SIM attribution caller.
- Evidence remains `BLOCKED_NATIVE_ATTRIBUTION_FIELDS`: fees, maker execution deviation, flatten execution deviation, realized net, and canonical NT event source -> SIM attribution caller remain unavailable. Prior P8 receipts remain preserved as superseded evidence.
- No duplicate formulas were added; orders remain disabled, Testnet remains `NOT_RUN`, Production remains `NOT_READY`, and P8 remains active/blocked.

## Recovery update: P8 canonical NT -> SIM typed bridge wired

- Exercised code revision: `2eaa7d8db213eb79d0eb558cc5378dcde102dfaf`; code commit: `2eaa7d8`.
- Current receipt: `evidence/P8-Paper-Shadow-Attribution-20261004-current-wire.json`.
- Canonical callback chain: `app/lattice_live.py --run-order-lifecycle -> NT Strategy.on_quote/on_order_filled/on_position_closed -> lattice_py.vendor_sim_attribution_bridge -> Rust SimAttributionBridge -> metrics-engine::MicrostructureTracker`.
- Step 1 complete: QuoteTick, OrderFilled, and PositionClosed callback fields are routed through one typed opaque bridge; quote and fill state share one native tracker.
- Step 2 complete: NT `instrument_id`, `last_px`, `last_qty`, `order_side`, `commission`, `ts_event`, and `realized_pnl` are preserved as native event fields. Lattice does not create a SIM fee, execution-deviation, or realized-net owner.
- Step 3 complete: the canonical receipt combines SIM metrics and NT-owned fields. The local probe has no fill/position-close event, so fees, maker/flatten execution deviation, and realized-net are `NOT_APPLICABLE_NO_FILL`; runtime event delivery remains unexercised.
- Fresh canonical run: exit `0`, status `WIRED_WITH_DATA_DEPENDENCY`, `orders_submitted=0`, `execution_client=false`, `testnet=NOT_RUN`, order gate `CLOSED`, Production `NOT_READY`.
- Release artifact `target/release/lattice_py.so` was rebuilt; `vendor_sim_attribution_bridge` was imported from the canonical alias. Local Python: `68 passed`; Rust workspace: passed; self-containment and compileall: passed.
- P8 remains `WIRED_PARTIAL`; P9 is not started. This does not prove Paper/Shadow runtime fills, Testnet, or Production.

## Recovery update: P9 fresh bounded Testnet lifecycle attempt blocked

- Exercised code revision: `335c1632165ba938c39cc1a628e5cbbcf21b588c`; receipt: `evidence/P9-Fresh-Testnet-Lifecycle-20261004-fail-closed.json`.
- This is the plan-defined P9 (`Fresh bounded Testnet lifecycle`), not the repository phase row labeled P9 Parameter calibration. The plan file remains authoritative; the numbering conflict is preserved and not silently relabeled.
- Fresh local gates passed: Python 68 tests, Rust workspace, self-containment, compileall, receipt validation. Fresh canonical read-only Testnet preflight/readback passed with exit 0, 135 QuoteTick, 45 TradeTick, 28 OrderBook callbacks, zero orders/positions, and clean reconciliation.
- One bounded order-enabled canonical attempt used the existing `app/lattice_live.py --run-order-lifecycle` path with post-only maker entry and explicit reduce-only flatten contract. It failed closed before entry submission because `instrument_trading` remained `null`; `entry_submitted=false`, `orders_submitted=0`, runner exit `1`, autonomous shutdown, independent readback zero orders/positions.
- Config restoration verified: `config/testnet.json` mode `0600`, `trading_enabled=false`, no `order_lifecycle` block. Order gate remains `CLOSED`; Production remains `NOT_READY`.
- Native blocker: pinned Binance adapter has InstrumentStatus source/API and periodic exchange-info polling, but `subscribe_instrument_status` is a no-op and initial status is retained in adapter cache without reaching the current Strategy caller. Do not default to `true` or retry orders.
- P9 remains `BLOCKED_PREREQUISITE`; next action is to repair the native initial InstrumentStatus delivery boundary, then rerun fresh preflight and a new bounded attempt.

## Recovery update: P9 native InstrumentStatus delivery blocker

- Current evidence revision: `d267935f95911aaf00f214f0b73656727033a0a7`; additive receipt: `evidence/P9-Fresh-Testnet-Lifecycle-20261004-instrument-status-blocker.json`; exercised code remains `335c1632165ba938c39cc1a628e5cbbcf21b588c`.
- Source/API is present at pinned NT revision: Binance Futures initial catalogue refresh requests symbol statuses and periodic polling can emit changes. However, initial refresh stores status only in the adapter status cache; `subscribe_instrument_status` does not emit an initial event.
- Canonical Strategy caller and fail-closed admission are present, but the fresh order-enabled run observed `instrument_trading=null` at the first quote. It exited `1` before entry submission with `orders_submitted=0`; no order/fill/flatten evidence was produced.
- Independent readback was clean: open orders `0`, open positions `0`; `config/testnet.json` restored to `trading_enabled=false` with no lifecycle block and mode `0600`.
- Classification: `BLOCKED_NATIVE_INSTRUMENT_STATUS_DELIVERY`; do not default to `true`, add a REST path, or retry orders. Next action is to expose/repair initial native InstrumentStatus delivery, then run a fresh signed preflight and new bounded lifecycle.

## Recovery update: P9 cache-native status fallback exercised

- Code revision: `033da31ccacca5ae3d6a6b4cf27bdcf7c4a7dfb5`; additive receipt: `evidence/P9-Fresh-Testnet-Lifecycle-20261004-cache-fallback-blocker.json`.
- Minimal canonical repair added NT Cache `instrument_status` fallback before order admission; callback and cache status sources are recorded separately. No default `true`, REST bypass, or vendor edit was added.
- Fresh bounded Testnet attempt after repair still observed `instrument_trading=null`, `instrument_status_source=null`, and failed closed before entry. `orders_submitted=0`, runner exit `1`, independent readback zero orders/positions, config restored.
- Native blocker is now narrowed: pinned Binance adapter has initial status only in its internal status cache; initial status is not emitted to NT Cache or Strategy, while periodic status changes can emit callbacks. P9 remains blocked and order gate remains `CLOSED`.

## Recovery update: P9 native initial status fix source-bound, runtime build blocked

- Parent evidence HEAD: `9fcfffc41c867673009a7c47b99e6814eace11d5`; source owner commit: `1070299e701a15dc84a928b60d60738a4bfe9c6c`; additive receipt: `evidence/P9-Native-Instrument-Status-Initial-Emission-20261005-blocked-build.json`.
- Native owner fix: initial Binance Futures catalogue refresh now calls existing `diff_and_emit_statuses` with `emit_status_changes=true`, so an initial `Trading` snapshot emits `InstrumentStatus(is_trading=true)` into the NT event path.
- Pinned vendor unit test passed: `common::status::tests::test_diff_emits_for_new_symbol`, exit `0`, `1 passed`.
- Source runtime build used the pinned Makefile/maturin path with single-job/thin-LTO resource profile but terminated with exit `143` after approximately 100 minutes during full PyO3 dependency compilation. No source artifact was installed; prebuilt wheel was not replaced.
- Therefore source fix is `SOURCE_API_AND_UNIT_PASS_RUNTIME_ARTIFACT_UNPROVEN`; no Testnet retry was made. P9 remains blocked, order gate `CLOSED`, Production `NOT_READY`.

## Recovery update: P9 source fix is runtime-artifact blocked

- Current pinned NT source is `1070299e701a15dc84a928b60d60738a4bfe9c6c`, with source tree hash recorded in `evidence/SOURCE-MANIFEST.json`.
- The vendor unit test for initial instrument status emission passed, but the source runtime build exited `143` before artifact installation; the retained prebuilt NT wheel remains the only loaded runtime.
- Current source repair is not Testnet runtime evidence. P9 remains `BLOCKED_BUILD_TIMEOUT`, order gate `CLOSED`, Production `NOT_READY`.

## Recovery update: P9 native status query API wired, imported runtime unavailable

- Parent code revision: `a9d4f37`; source NT facade revision: `daf06389`; additive receipt: `evidence/P9-Native-Status-Query-20261005-runtime-unavailable.json`.
- Native owner/API: `BinanceFuturesHttpClient::request_symbol_statuses` is exposed as `load_binance_instrument_statuses`; the canonical order runner queries it before RuntimeUniverse admission.
- The retained prebuilt NT `2.0.0rc4` wheel does not expose the new symbol. The runner therefore exits `1` before LiveNode/venue access with `orders_submitted=0`, structured status `BLOCKED_NATIVE_STATUS_QUERY_RUNTIME_UNAVAILABLE`, and no Testnet evidence.
- Source runtime build remains blocked by the earlier bounded exit `143`; no wheel replacement or Testnet retry was made. Order gate remains `CLOSED`, Production `NOT_READY`.

- Fresh P8 Testnet lifecycle observation: `evidence/P8-Paper-Shadow-Attribution-20261006-orderfilled-positionclosed-cohort.json`; raw runner/readback files are under `evidence/raw/` with the same basename.
- The canonical `--run-order-lifecycle` path used a fresh `0600` temporary config, one `0.001 BTC` BUY entry, and `expected_outcome=ANY`. Native signed status/admission and reconciliation passed; one LIMIT post-only, non-reduce-only maker entry was submitted and accepted, then canceled after zero fill. No flatten was submitted because no position existed.
- Observed outcome is `PARTIAL_COHORT_OBSERVATION_ONLY`; runner status `PARTIAL_PASS_TESTNET_MAKER_NO_FILL`, business exit `2`, process exited autonomously, stderr was empty, and independent read-only readback exited `0` with zero open orders/positions.
- Runtime attribution counts were `fill_updates=0` and `position_close_events=0`; fee, realized net, maker execution deviation, and flatten execution deviation remain `NOT_APPLICABLE_NO_FILL`. No synthetic fill or position event was injected.
- The project config was restored/verified unchanged: mode `0600`, `trading_enabled=false`, no `order_lifecycle`; order gate remains `CLOSED`, Production remains `NOT_READY`. A real fill/position-close cohort is still the next dependency.

## Recovery update: P8 real NT OrderFilled/PositionClosed cohort observation

- Current metadata HEAD: `7460093dc0980625f2a006e910b2baa5a778d4a5`; exercised canonical business code is included at this HEAD, with NT submodule `9a34c92e8db532a0f463a76c0d65580ea8a4881a`.
- Canonical NT wheel was built with the bounded profile (`CARGO_BUILD_JOBS=1`, `UV_CONCURRENT_BUILDS=1`, thin LTO, 16 codegen units, opt-level 2), installed into `.venv-nt-wheel`, and independently verified. Wheel SHA-256 is `c4a338c0bd5d962f99c8f9a45472e214523f01f364140fafb285768cb617f29e`; loaded `_libnautilus` SHA-256 is `d34dba3d7814a03e0c50e62b9bb47e5a8be6d57dfdcc1945ddd171ccdaf8fef2`.
- Both native APIs are imported from the canonical runtime: `load_binance_instrument_statuses` and `load_binance_position_risk_max_notionals`. The project-owned native position-risk query is called before RuntimeUniverse admission; BTCUSDT returned status `TRADING` and max notional `500000000`.
- Fresh full-topology read-only preflight at current HEAD exited `0`: `138` QuoteTick, `47` TradeTick, `29` OrderBook callbacks, zero callback errors, monotonic sequence, and independent readback zero open orders/positions.
- Current P9 receipt: `evidence/P9-Fresh-Testnet-Lifecycle-20261005-current.json`; raw logs: `evidence/raw/P9-Fresh-Testnet-Lifecycle-20261005-current.log` and `evidence/raw/P9-ReadOnly-20261005-final.log`.
- One bounded canonical Testnet order attempt passed native status/risk/admission, submitted one `0.001 BTC` LIMIT post-only maker-only BUY at `86107.40`, received no fill, and canceled terminally. No position existed, so no flatten was submitted. Actual order submit count was `1`; runner business exit code was `2`; independent readback was zero orders/positions and terminal clean.
- Classification is `PARTIAL_TESTNET_MAKER_NO_FILL_OBSERVATION`, not PASS and not full-fill/flatten lifecycle evidence. Testnet fill outcomes remain observation-only; attribution fill/commission/execution-deviation/realized-net samples are unavailable because no fill occurred.
- Config restoration was independently verified: `config/testnet.json` mode `0600`, `trading_enabled=false`, no `order_lifecycle` block. Order gate remains `CLOSED`; `LongDuration_Testnet_Stability_SeparateGate` remains pending; Production remains `NOT_READY`.
- Local gates at current HEAD passed: Python `73 passed`, Rust workspace/all-targets, project crate fmt, clippy, compileall, self-containment, and receipt validation. Vendor warnings remain separate external-owner warnings.

## Recovery update: P9 stability late-fill repair and external balance blocker

- The pre-fix stability receipt `evidence/P9-Stability-20261005-pre-fix-late-fill.json` is preserved at code revision `a39264272b9ec7c604d28ed8fdc567919c8ca8c2`. It is `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE_LATE_FILL_RACE`: entry filled `0.0007`, early reduce-only flatten filled `0.0007`, then late entry fill `0.0003` arrived; the aggregate lifecycle was unflat/fail-closed despite independent remote readback zero orders/positions.
- RED -> GREEN repair is committed at code revision `07394ae8dd6a3a90ca4aaf12fb57ad93a14b69ed`: canonical flatten readiness now requires `entry_terminal=true` and actual entry quantity greater than flattened quantity. The new deterministic late-fill regression and full local gates passed; Python suite is `74 passed`.
- Fresh current-head read-only preflight at `07394ae` exited `0`, observed `115` QuoteTick, `46` TradeTick, `28` OrderBook callbacks, zero callback errors, monotonic sequence, and zero open orders/positions on independent readback.
- Current stability receipt: `evidence/P9-Stability-20261005-current.json`; raw logs: `evidence/raw/P9-Stability-20261005-pre-fix-late-fill.log`, `evidence/raw/P9-Stability-20261005-fixed-insufficient-balance.log`, and `evidence/raw/P9-ReadOnly-20261005-fixed-preflight.log`.
- The post-fix bounded stability attempt configured `cycles=2`, `hold_after_flatten_secs=30`, and `max_runtime_secs=120`. Native status/risk/admission passed, but the entry was rejected before submission by `INITIAL_MARGIN_EXCEEDS_FREE_BALANCE`: free balance `0.00000000 USDT`, required initial margin `8.58811000 USDT`. `orders_submitted=0`; no fill/flatten lifecycle was exercised.
- Classification is `BLOCKED_TESTNET_INSUFFICIENT_FREE_BALANCE`, not a stability PASS and not a no-fill lifecycle sample. Do not retry order-enabled Testnet while the external balance blocker remains; a fresh bounded authorization/preflight is required after the account state changes.
- Config restoration was independently verified: `config/testnet.json` mode `0600`, `trading_enabled=false`, no `order_lifecycle` block. `LongDuration_Testnet_Stability_SeparateGate` remains pending/blocked by external balance; order gate remains `CLOSED`; Production remains `NOT_READY`.

## Recovery update: P9 fresh bounded stability no-fill fail-closed

- Current exercised code revision: `19910bd8dbbec38b9187432951b27bed4fa3cdc9`; additive receipt: `evidence/P9-Stability-20261006-no-fill-fail-closed.json`; raw lifecycle log: `evidence/raw/P9-Stability-Resume-20261006T021531Z.log`.
- Fresh canonical read-only preflight exited `0`: `181` QuoteTick, `17` TradeTick, `28` OrderBook callbacks, zero callback errors, monotonic sequence, and independent zero open orders/positions.
- The fresh signed current account snapshot observed USDT total/free `4988.27982970`, locked `0.00000000`; the prior insufficient-free-balance receipt remains immutable history and is no longer the active blocker.
- The authorized bounded canonical lifecycle passed native status/risk/admission, submitted and received `OrderSubmitted`/`OrderAccepted` for one `0.001 BTC` LIMIT post-only maker-only BUY at `85992.80`, then canceled terminally at its bounded `20` second timeout. There was no fill, position, or reduce-only flatten.
- Runner process and receipt exit code are both `1`; status is `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE`, `cycles_completed=0/2`, no post-flatten hold. This is not a stability PASS or a fill/flatten attribution sample.
- NT cache and independent native readback both observed zero open orders and zero open positions. Config restoration was byte-exact and independently verified: project-local `config/testnet.json` mode `0600`, `trading_enabled=false`, no `order_lifecycle` block. Order gate remains `CLOSED`; P8 remains independently `WIRED_WITH_DATA_DEPENDENCY`; Production remains `NOT_READY`.
