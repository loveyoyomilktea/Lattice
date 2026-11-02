# Lattice Clean-Room Phase Progress

This table is the execution order for the clean-room remediation. Evidence boundaries remain separate: Local, Paper/Shadow, Testnet read-only, Testnet orders, and Production do not promote one another.

| Phase | Capability | Native owner | Canonical caller | State | Gate |
|---|---|---|---|---|---|
| P0 | Provenance and source-build cleanup | Pinned NT source/provenance + project `lattice_py` runtime | `app/lattice_live.py --run-data-only` | COMPLETED | Read-only smoke exit 0; zero orders/positions |
| P1 | Deterministic local lifecycle matrix | Canonical Lattice classifier + deterministic mock venue | `run_mock_lifecycle_observation` + lifecycle classifier | COMPLETED | Full/no-fill/partial local paths reproducible |
| P2 | Testnet lifecycle outcome observation | NT ExecutionClient + canonical lifecycle strategy | `--run-order-lifecycle` | OBSERVATION_ONLY | Record actual venue outcome; no expected full-fill gate |
| P3 | Testnet no-fill outcome observation | NT terminal callbacks + canonical lifecycle strategy | `--run-order-lifecycle` with explicit observation metadata | OBSERVATION_ONLY | Record actual fill/no-fill/partial; no expected no-fill gate |
| P4 | Post-only/reduce-only rejection gates | NT rejection events + Binance adapter wire semantics | `--run-order-lifecycle` | PENDING | Separate provider rejection receipts |
| P5 | Multi-instrument isolation | NT per-instrument state + RuntimeUniverse/admission | `--run-data-only` | PENDING | Read-only multi-symbol run |
| P6 | Active-position/trading-stream reconnect | NT ExecutionClient socket/reconciliation | Existing reconnect/lifecycle modes | PENDING | Separate bounded order reconnect |
| P7 | Canonical circuit-breaker wiring | Native market-maker-rs CircuitBreaker | Canonical quote/admission wire | PENDING | Native owner/caller proof |
| P8 | Paper/Shadow attribution | NT events + SIM metrics-engine | Canonical Paper/Shadow path | WIRED_WITH_DATA_DEPENDENCY | Layered owners plus fresh NT read-only QuoteTick callback cohort; fill/position event cohort pending |
| P9 | Parameter calibration | Native quote/risk owners | Canonical Paper/Shadow observation | PENDING | Stratified cohort; no premature promotion |
| P10 | Production readiness | Production operations + same application path | Production canonical path | PENDING | Separate production authorization/canary |

## Current boundary

- Active phase: `P8`
- Order gate: `CLOSED`
- Production: `NOT_READY`
- P8 current receipt: `evidence/P8-Paper-Shadow-Attribution-20261006-orderfilled-positionclosed-cohort.json`; status `WIRED_WITH_DATA_DEPENDENCY`; fresh bounded canonical lifecycle observed a post-only entry accepted then canceled with zero fill, so no OrderFilled/PositionClosed event occurred and dependent attribution fields remain `NOT_APPLICABLE_NO_FILL`.
- Latest P2/P3 Testnet results: observation-only; historical outcomes preserved and not used as expected-result PASS/FAIL gates
- Read-only full topology callback/reconciliation: PASS
- Read-only market-stream reconnect: `PASS_TESTNET_RECEIPT_ONLY`
- Vendor NT diagnostics: removed in P0; pinned source clean

## P1 local deterministic matrix

- Receipt: `evidence/P1-Local-Mock-Venue-Lifecycle-Matrix-20261003.json`
- Code revision: `f840c7337d9680dcd7faece5f886c3498f69e718`
- `FULL_FILL`: maker entry -> actual flatten -> flat, exit `0`
- `NO_FILL`: entry -> accept -> cancel -> flat, exit `0`
- `PARTIAL_FILL`: partial entry -> cancel -> actual-quantity flatten -> flat, exit `2`
- Full Python suite: `36 passed`

P2/P3 Testnet executions remain observations of actual liquidity outcomes. They do not require or prove a specific fill branch.

## P0 acceptance

1. Preserve pinned source revisions, receipts, checkpoint, task matrix, and handoff.
2. Verify the prebuilt NT wheel and project `target/release/lattice_py.so` independently.
3. Run local tests and one canonical read-only smoke with zero orders.
4. Restore vendor NT to the pinned clean revision.
5. Remove source-built NT target/artifact and source-build virtual environments.
6. Preserve `.venv-nt-wheel`, project `target/release/lattice_py.so`, source identity records, and all evidence receipts.
7. Re-run wheel import, `lattice_py` import, local tests, and canonical read-only smoke.
