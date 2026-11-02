# Dynamic Signal Integration Adapter Contract

Status: PARTIAL

`DynamicSignalProducer` is a native source owner, not a canonical live consumer. The
existing API can compute proposals only after stateful observation. There is no
existing getter-only API that permits canonical consumption without a new
cross-module control wire. Do not call `proposal` with fixture state and label the
result live.

## Required Adapter Boundary

The adapter must own one `DynamicSignalProducer` per canonical signal owner epoch
and symbol scope. It must expose the following stateful operations as one approved
Rust/PyO3/canonical boundary:

- **Policy input:** validated `DynamicSignalPolicy`, including units, bounds,
  update interval, freshness, weight provenance, and insufficient `Pause`/`Widen`
  behavior.
- **Observation input:** every accepted native quote/trade observation with
  symbol, native owner epoch, event timestamp, received timestamp, and source
  identity. Missing or out-of-order observations must fail closed.
- **Proposal output:** `DynamicSignalProposal` with quality, action, parameters,
  source, `as_of_ms`, evaluated time, sample counts, coverage, and update interval.
- **Application boundary:** an explicit caller-owned decision to rebuild and
  revalidate the affected quote state. Proposal parameters must not silently
  mutate `LiveSignalState`, quote configuration, gamma, or kappa.

Existing native entry points are `DynamicSignalProducer::observe(symbol, &state,
received_at_ms)` and `DynamicSignalProducer::proposal(symbol, now_ms)`. Observation
must read the same `LiveSignalState` already fed by the canonical trade callback,
after every accepted trade; a timer poll cannot recover skipped coverage. Event
and receive times are epoch milliseconds (canonical NT event nanoseconds require
explicit conversion). Bucket volume is base quantity in the trade-size unit;
VPIN and weight values are dimensionless; widening is relative bps. Export every
proposal field without inventing quality or timestamps.

The apply API does not exist. Its contract must validate symbol, owner epoch,
parameter version, freshness, and quality before atomically switching a parameter
epoch. Window/bucket changes require explicit OFI/VPIN rebuild semantics and fresh
VPIN warmup: legacy-bucket quantiles cannot certify the new bucket regime. The
current producer rejects switching owners, so rebuild requires a fresh producer
and invalidated history, not an unnoticed owner swap. Policy weights are supplied
provenance, not calibrated estimates; existing impact uses equal OBI/flow weights
and has no setter for proposal weights. A Pause must suppress quote admission;
Widen must remain subject to current tick/spread bounds and must never bypass
native warmup. Read-only observation of an action is not enforcement.

This is stateful observe/apply control across `app/lattice_live.py`, PyO3, and
`crates/lattice-adapter`; it is outside the existing getter-only allowance and
must be approved as a new wire before implementation.

## Acceptance Gates

1. Cold start and insufficient observations remain fail-closed (`Pause` or the
   configured bounded `Widen`), never benign/continue.
2. VPIN warmup remains mandatory: fewer than the configured samples or coverage
   yields no dynamic parameters and no non-toxic inference.
3. Complete-day volume remains strict: a day is valid only with contiguous
   observations and exact midnight boundary coverage. No extrapolation across a
   missing midnight observation.
4. Stale event/receive timestamps, owner epoch changes, resets, and out-of-order
   events produce an unavailable/blocked result.
5. Any dynamic quote application must preserve the existing gamma/kappa contract;
   this item does not calibrate, replace, or implicitly update gamma/kappa.
6. Only after the adapter is wired and loaded can canonical readiness be assessed.
   Native source tests remain PASS; live canonical integration remains PARTIAL.

No vendor, config, or Production changes are in scope for this contract.
