# Protection freshness and funding scheduling — local slice

## Quality successor

Library lint refactor committed9a5064a: strict three-package `--lib -- -D warnings` exit0, vendor dependency warnings retained. Strict `--all-targets` still exit101 from source-including integration tests dead_code, not promoted to PASS. Official Rust re-run279 passed/0 failed. Frozen Lattice rebuild exit0, alias atomically installed SHA256 ec8c4f37901cfaabe70c218d1fb7dce7ad869e7635990a9234e4f1cab3301bad. Full installed Python1330 passed/266 subtests (/root/lattice-quality-final-python.log). No changes to NT wheel.

RetirementSnapshot alias edit resides with pre-existing uncommitted retirement API in maker_slots.rs. Partial staging correctly refused absent index signature; do not treat all dirty source as committed. Baseline current promotion records this explicitly.

## Earlier slice evidence

Status PARTIAL. No venue HTTP or account/order access performed.

Current changes:
- Same Strategy validates original reported account fingerprint/freshness on quote admission and independent coordinator. It never reuses a now-stale baseline to grant normal entry. Changed report requires absent external cashflow coverage; manual latch, no inferred zero flow. Existing risk-trigger reason is preserved. This is a conservative reject seam, NOT complete AccountState/flow/day handling.
- FundingPagePoll schedules one bounded synchronous loaded native query on existing caller executor, delivers result on owner callback, no retries, one outstanding page, explicit timeout. No ledger or second executor. Running native HTTP cannot be canceled by Python Future; owner executor shutdown can still wait for HTTP completion.
- _request_funding_page/_progress_funding_query wired as internal methods. Public query_funding_page control action remains BLOCKED: loader currently creates its own HTTP client, shared request-weight/quarantine owner linkage not proven. No config flag can enable it. Helper validation tests use actual loaded SPOT rejection before HTTP; scheduler fixture tests are local orchestration only.
- Failed background query no longer starves coordinator protection/managed-stop/readback. Local regression observed missing readback RED, then actual registered caller GREEN.

Evidence:
- Final canonical Python1330 passed/266 subtests, /root/lattice-current-final-python.log.
- Official cargo test --offline --release -p lattice-adapter -p lattice-runtime -p lattice-py exit0, /root/lattice-current-rust-gates.log. Not substituted with extracted harness.
- Strict clippy --all-targets -- -D warnings exit101: existing maker_close map_or, target_regime doc continuation, maker_ladder sort, maker_opening_financing map_or (six lib errors); vendor warnings also present. Ordinary clippy exit0 with warnings, /root/lattice-current-clippy-warnings.log. No suppression or unrelated formatting/refactor performed. STRICT QUALITY GATE NOT PASS.
- Python compileall and git diff --check pass.
- Existing native loaded artifacts unchanged, no wheel rebuild/install in this slice.

Remaining real blockers:
- Native financing producer full-account provenance, leverage/margin contract and reservation completeness.
- Shared native funding query/governor/quarantine binding before public runtime query activation.
- External cashflow coverage and day-boundary baseline/reset policy; changed account reports intentionally block.
- Approved numeric direction/target/band/time-stop/exit configuration missing (authoritative plan section14; prior parameter gap preserved). Bindings alone do not select an unapproved baseline.
- Close cost allocation/scheduling and execution-driven lifecycle, not Cache mutation injection.
- Production orders separately require explicit authorization/fresh signed preflight after safety closure.

No claimed full-system completion or Production readiness. Pre-existing worktree retained.
