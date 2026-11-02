# M1a recovery current state — 2026-10-20

Status: PARTIAL / M1a NOT CLOSED. Production readiness NOT_READY.

## Recovery and commits

Original recovery HEAD: 11fbff6822c7052c5ab49f81478091b9292b6e77.
Recovery backup: /root/lattice-recovery-backups/20261020-090019 (root and all three vendor patches plus untracked archives).
Unassigned historical documents/evidence and standalone tests preserved in root stashes. NT and MMRS pre-recovery source preserved in vendor stashes. SIM format/import-order-only noise restored; no semantic source deleted. Two dead universe sockets removed. PID 331228 historical final exit receipt remains missing; no replacement receipt invented.

- a93eb6c: native slot dispatch boundary, undispatched withdrawal, retirement tests.
- ff3086b: bounded financing refresh caller and focused regression contexts.
- f81e020: recoverable quote callback pending and full-suite contract repairs.
- vendor MMRS 48e746d, parent 1672c4a: authoritative-equity halt/replay contract, 33 direct tests passed.
- 4aba9e4: dynamic symbol startup has no configured execution quantity; regression added.

NT source recovery is pinned at c0b59762ee (network 6eb39ac716 plus publication/Binance caller c0b59762ee), parent 726000f. This is source preservation with remaining incomplete live contracts, not Production capability approval. Loaded NT wheel is unchanged. Root/vendor clean-worktree checks follow the evidence commit.

## Runtime artifact

Lattice incremental release build exited 0. Actual import: /root/lattice-native-integration/target/release/lattice_py.so.
SHA256: e93b9abcd347f4bf180783f38a86f40aaf1a16e567537d1877ebfeedce64ee38.
Loaded exports begin_dispatch and abort_undispatched verified. NT wheel was not rebuilt or replaced in this recovery.

Native QuoteSlots marks transport crossing before dispatch; only proven undispatched commands may withdraw intent/reservation. Earlier dispatched groups retain identities/reservations. FinancingRefreshPending is handled in both quote and timer callers. Source/local tests do not prove a live partial batch.

## Local tests

/root/lattice-recovery-full-pytest-verified.log: final full suite after startup/fixture fixes, 1330 passed, 226 subtests passed, exit 0. Earlier 1329-pass and subsequent four-fixture-failure logs remain historical.
Rust pending/retirement tests passed. MMRS circuit_breaker direct suite: 33 passed, exit 0. Existing vendor compiler warnings remain warnings, not failed tests.

## Production evidence

/root/lattice-recovery-production-preflight.log: PASS_PRODUCTION_NATIVE_READBACK_CAPABILITY, exit 0, 30 configured symbols CLEAN, orders_submitted=0. Account observation is REPORTED_ACCOUNT_ONLY; opening=null; complete_financing_provenance=false. This read-only run does not prove a nonempty lifecycle.

/root/lattice-recovery-production-lifecycle-startup-failure.log: initial startup KeyError from missing dynamic entry quantity, exit 1, no submitted order. Fixed in 4aba9e4.

/root/lattice-recovery-production-lifecycle.log: second canonical order-enabled attempt at 4aba9e4, bounded at 300 seconds, stopped early on HTTP 429 quarantine using same-node RuntimeUniverse stop operation recovery-http429-stop-38082. Actual runner exit 1; status FAIL_CLOSED_PRODUCTION_ORDER_LIFECYCLE; orders_submitted=0. Direction gate remained paused/warming. Remote terminal readback UNKNOWN due quarantine; shutdown listen-key close also failed. Local stop snapshot had zero open orders/positions/inflight; it is not independent remote proof.

Process PID 38082 exited; socket removed; original production config restored with trading_enabled=false. No restart/probe is authorized by expiry guessing or by process-local quarantine disappearing. Preserve quarantine and diagnose request budget locally before another venue run.

## Remaining gates

M1a blocked: provider quarantine, direction readiness, complete financing/reservation binding, real maker submit/fill, nonempty protection/Hedge close, reservation release, fresh remote terminal proof. M1b-M3 dependency gate remains blocked. No fill is an observation; this run fails acceptance because required evidence is absent and runner exited nonzero.
