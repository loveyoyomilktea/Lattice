# PRODUCTION_ACTIVATION_V1

Status: S0 contract, Q0 only. Native enforcement and runtime integration are S3 requirements, not capabilities established by this document.

## Authority and ownership

The approved construction plan authorizes bounded Q1–Q4 execution only after its safety predicates. The Python supervisor requests activation and collects evidence; it does not own exchange transport, rate limiting, reservations, order state, account state, or remote cleanup. Every venue action remains in app/lattice_live.py → RuntimeUniverse/admission → NT LiveNode/Data/Execution/reconciliation.

config/production.json is the sole Production credential/configuration source. A lease contains no credentials. Existing quarantine, scope bindings, pending markers, cooldown/manual states must not be deleted or rotated to enable an action. Permission to attempt recovery is not proof that provider recovery succeeded.

## Scope

Q0: offline only. Q1: bounded public/signed native reads and data callbacks, orders disabled. Q2: one frozen symbol lifecycle. Q3: frozen multi-symbol lifecycle. Q4: previously accepted symbol set, maximum explicit 24h session. Non-Q0 sessions require explicit run identity, account/environment binding, action allowlist, symbol scope, immutable risk/config identity, request bounds, start/expiry and cleanup deadlines. No automatic renewal or scope expansion.

Opening risk is prohibited until native permission and fresh preflight are observed. Queue admission is not sending authority: NT rechecks permission immediately before transmission. Stop/expiry removes new-risk permission first; bounded recovery actions remain limited to known owned identities and never override provider bans. Historical remote UNKNOWN is immutable; a fresh remote readback is a separate time/scope observation.

## Eight-node successful evidence sequence

1. CLOSED_SNAPSHOT: config trading=false, no active lease; capture governor/quarantine state, code/artifact identities and process/manifest scope.
2. OPEN_REQUESTED: freeze allowed scope/deadlines and record requested authority.
3. OPEN_EFFECTIVE: detached native readback confirms effective capability for this run. File writes, supervisor booleans and allocated IDs do not satisfy this node.
4. EVIDENCE_CAPTURED: retain exact native request/order/event IDs and actual statuses; no manufactured required events.
5. REVOKE_REQUESTED: request immediate new-risk withdrawal; invalidate queued candidates.
6. REVOKE_EFFECTIVE: native readback confirms permission removed; in-flight unknown identities remain accounted for.
7. TERMINAL_OBSERVED: fresh local snapshot and separately identified native remote readback, with request/response spans and coverage. Local inflight is not a remote REST field.
8. RESTORED_CLOSED: active lease removed/expired, config trading=false, network permission closed, processes/connection state observed, unrelated config identity unchanged.

Each node records UTC wall time, monotonic interval with process/clock epoch, run ID, requested/effective Q level and source of facts. Missing nodes cannot be inferred. Failed activation uses an explicit partial/failure record rather than synthetic successful nodes. Native unavailable means ACTIVATION_NATIVE_ENFORCEMENT_UNAVAILABLE, not successful Q1 activation.

## Recovery and failure

One bounded activation attempt; cooldown longer than lease ends that session without renewal. No implicit re-probe on 418/manual. Failed opening rolls back only this request's safe local changes and records readback; failed restoration halts further real sessions. Continue independent Q0 remediation, not a second runner. Supervisor timeout escalates interrupt → bounded grace → terminate/kill → reap with explicit exit/signal; forced termination never claims autonomous clean shutdown or remote flatness.

Config restoration must not overwrite concurrent unrelated edits. Any mismatch is a restoration failure, retained for diagnosis. Redaction precedes persisted stdout/stderr; error paths must not serialize secrets. Failed evidence persistence prevents acceptance. finally is not kill-9/crash safety: durable lease plus native enforcement, startup Paused and reconciliation must be proven in S3 before real activation.

## S0 boundary

S0 tests validate control/receipt behavior using local fixtures and subprocesses only. They are not native activation, venue preflight, live orders, host-wide enforcement, full protection restore or remote terminal evidence. Until S3 supplies verified native activation capability the supervisor must fail closed before changing real trading/quarantine permissions or starting a venue-capable process.
