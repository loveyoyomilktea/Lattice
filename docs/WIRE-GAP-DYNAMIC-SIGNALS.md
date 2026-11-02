# Dynamic Signals: Minimal Wire Gap

Status: PARTIAL

## Scope

`lattice_adapter::live_signals::DynamicSignalProducer` is a Rust source owner only. It
can observe an existing `LiveSignalState` and emit a `DynamicSignalProposal`, but no
canonical Nautilus `Strategy` caller consumes that proposal today.

The existing PyO3 surface exposes `LiveSignalState` for the legacy signal path only.
It does not expose `DynamicSignalProducer`, and `app/lattice_live.py` does not route
Strategy callbacks into dynamic-signal observation or proposal consumption.

## Minimal Missing Wire

A safe integration needs one explicit, cross-module owner boundary spanning the
canonical Strategy callback, PyO3, and `crates/lattice-adapter`:

- **Policy input:** a validated `DynamicSignalPolicy`, including units, bounds,
  freshness, update interval, insufficient-data action, and operator/research weight
  provenance.
- **Observation input:** every accepted native quote/trade observation with symbol,
  source identity, event timestamp, receive timestamp, and the native signal-owner
  epoch. Skipped, stale, or out-of-order observations must fail closed.
- **Proposal output:** a typed `DynamicSignalProposal` containing quality, action,
  optional parameters, provenance, `as_of_ms`, evaluation time, sample counts,
  coverage, and update interval. No fields may be inferred or silently normalized.
- **Application boundary:** an explicit caller-owned decision that validates symbol,
  owner epoch, parameter version, freshness, and quality before rebuilding and
  revalidating quote state. Proposal output must not silently mutate legacy signal
  state, quote configuration, gamma, kappa, or order admission.

`DynamicSignalProducer::observe` is stateful and must remain coupled to the same
native owner already receiving the canonical event stream. The existing
`DynamicSignalProducer::proposal` method is read-only only after that observation
state has been updated; exposing it alone cannot create a live integration. A minimal
typed read-only PyO3 binding is therefore not sufficient for canonical Strategy use
unless an immutable, already-owned proposal snapshot is provided by an approved
upstream boundary.

## Boundary Coverage

No midnight coverage may be invented. A complete UTC day requires explicit boundary
registration at the exact UTC midnight and contiguous observations satisfying the
configured gap bound. Without boundary registration, the producer must remain
PARTIAL/fail-closed and must not certify complete-day volume from fixture timestamps,
short windows, or extrapolation.

No calibration is permitted from fixtures. Policy weights, flow targets, bucket
settings, and toxicity parameters remain explicit operator/research inputs with
provenance; this work does not fit gamma/kappa or derive production defaults.

## Decision

Stateful `observe`/`apply` integration is **PARTIAL** pending an approved owner/epoch/
freshness wire and canonical Strategy caller. Do not add a PyO3 or Strategy method that
mutates signal state, applies proposals, changes quote parameters, or grants execution
permission as part of this source-only slice.

The existing native producer tests remain the evidence for source behavior. They do
not establish PyO3 loading, canonical Strategy reachability, live feed completeness,
Paper/Testnet readiness, or Production readiness.

No vendor, configuration, or Production changes are in scope.
