# M1a–M8 construction contracts

Authoritative execution plan: `.hermes/plans/2026-10-20_223959-lattice-m1a-m8-construction.md`. S numbers are construction phases, not M capability renumbering. This document freezes evidence and ownership rules; proposed native contracts do not become implemented merely by being listed.

## Baseline

M1a remains M1A_LOCAL_CURRENT_REVISION_PASS, local only. Exercised code revision is `3a4741d9cdb163584a38be89ff73728f446476c9`; acceptance commit is `b6bff3a5cf4ef2d9fcd692e421766195dd89bc8a`. Preserve `evidence/M1A-Local-Current-Revision.json` and original logs/hashes. Starting permissions: NOT_GRANTED, network_requests_permitted=false, trading_enabled=false. Historical remote state remains UNKNOWN. New facts are append-only observations, not replacements for history.

## Owners and versions

NT: native book/account/order/position/transport/terminal facts; MMRS: existing GLFT/flow/protection algorithms; Lattice Rust: Target/quote adaptation/quantity/risk coordination; SIM: microstructure metrics. Python wires callbacks, control and receipts only. No second book, equity ledger, reservation owner or rate limiter.

Construction introduces separately versioned contracts: PRODUCTION_ACTIVATION_V1, CONSTRUCTION_RECEIPT_V1; S1 PROTECTION_STATE_V2/INCOME_INTERVAL_V2/ACCOUNT_FACT_CUT_V1; S2 REDUCTION_ACTION_V1/ATTRIBUTION_V2/OBSERVATION_QUEUE_V1/STOP_RECOVERY_V1; S3 REQUEST_OUTCOME_V1/SCHEDULER_BUDGET_V1; S4 PORTFOLIO_ADMISSION_SCOPE_V2; S5 TARGET_POLICY_V2/TARGET_RELATIVE_QUOTE_V2/EQUITY_CUT_V1/MICROSTRUCTURE_RESULT_V2/MARKET_QUALITY_V1. Producer and consumer must name the same actual version; future names alone prove no source/API, caller, loaded or runtime capability.

V1 quote/Target evidence is preserved. Valid Target=0 is not identical to expired/paused Target. Hedge close identifies the actual leg/PositionId; opposite opening is never labelled reduction. q_error = actual net base − target base, while gross/pending risk remains separately bounded. Maker entry stays post-only. Stop/urgent cleanup may use explicitly scoped reduce-only taker; ordinary inventory repair does not silently become taker.

## CONSTRUCTION_RECEIPT_V1 semantics

Store per-stage/run source.json, tests.json and raw logs, artifact.json, runtime.json, activation.jsonl, acceptance.json and commit-map.json in `evidence/construction/<stage>/<run_id>/`.

Keep four axes independent: source_status, loaded_status, production_status, recovery_status. SOURCE_LOCAL_ACCEPTED permits dependent offline development; DELIVERED_AT_Qn additionally requires exact installed artifact functionality, corresponding real Qn facts and successful recovery. No event means PARTIAL_NO_REQUIRED_EVENT for that predicate, not fabricated fill/close/reversal and not automatically a strategy failure.

Source provenance names actual parent/vendor commits and optional frozen dirty-input hashes. An artifact_input_commit identifies what was built, not the later evidence commit. Evidence commits cannot contain their own future hash: record them in a later stage index/commit map. For Python-only S0, build/install are NOT_REQUIRED, artifact input is the source commit, and existing actual loaded hashes remain separately observed baseline artifacts, not rebuilt ones.

Every command log contains command, scope, start/end timestamp and independent process exit code. Report actual tests/failed/skipped counts and assertions; a PASS-looking JSON cannot override a nonzero exit. A child summary is not acceptance. Raw fixture/loopback observations are LOCAL, never VENUE. Event/request/order identities and scope must allow reported totals to be recomputed.

DELIVERED receipts require successful eight-node activation/recovery evidence per PRODUCTION-ACTIVATION-CONTRACT.md, exact run/Q/symbol scope, native effective/withdrawn facts, bounded time, requested required predicates actually observed and actual runner exit. Q0 never grants Production delivery. Configuration writes and supervisor declarations are insufficient to establish native authority.

## Ordering and integration

S0 → S1/S2 safety → S3/B1 → S4 blanket-guard replacement → S5/B2 → S6 → S7 → S8. S4 source tests may establish local acceptance but actual A-open/B-submit requires S7. M1a is not reopened. MMRS/SIM/NT files can be exclusive leaf tasks; app/lattice_live.py is parent single-writer. Parent owns commits, native build/install and real sessions. No build while input writers remain live.

Build targets/venv/profile remain as LATTICE_BUILD_BASELINE.md. B1 and B2 each plan one NT and one Lattice release build, after dependency repair/audit/source freeze; Python-only changes do not rebuild native. Rebuild actual changed native semantics; preserve canonical artifacts/evidence; never cargo clean all targets.

## Required concrete failure classifications

ACTIVATION_NATIVE_ENFORCEMENT_UNAVAILABLE, ACTIVATION_NOT_EFFECTIVE, MANUAL_PENDING_UNRESOLVED, SCOPE_MIGRATION_REQUIRED, VENUE_418, PREFLIGHT_FOREIGN_EXPOSURE, PARTIAL_NO_REQUIRED_EVENT and RESTORATION_FAILED must retain exact failing predicate and last observed state. Native request results distinguish confirmed unsent, ambiguous sent, structured venue rejection and authoritative terminal. Do not release unknown reservations, relax fail-closed, rotate scope or remove quarantine files to achieve progress.
