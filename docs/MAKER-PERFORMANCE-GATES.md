# Maker Performance Gates

## Status

This is a read-only Stage7 baseline preparation document. It records the current native/Python path, the workload contract, reproducible local commands, and the evidence boundary.

**Performance claim: UNVALIDATED.** Stage2/Stage3 activation has not been verified. No end-to-end maker latency number is claimed here. Existing lifecycle receipts are operational evidence, not a performance benchmark.

No vendor, configuration, credential, network, or commit action is part of this document.

## Exact Current Hot Path

The current source-level maker path is:

```text
NT QuoteTick callback
  -> BoundedOrderLifecycleStrategy.on_quote
  -> ctx.quote_engine.observe_tick(..., quote.ts_event, quote.ts_init)
  -> quote_observation_decision receipt event
  -> native quote plan / native signal and portfolio observations
  -> native venue/risk admission
  -> entry preflight/readiness gate
  -> NT OrderFactory.limit(..., post_only=True, reduce_only=False)
  -> ctx.exposure_ledger.submit(..., quote.ts_event, self.clock.timestamp_ns())
  -> NT Strategy.submit_order
  -> NT on_order_submitted / on_order_accepted callbacks
  -> native cache and lifecycle reconciliation
```

Relevant current source locations:

- `app/lattice_live.py:3123-3333`: `on_quote` receives the NT `QuoteTick`, calls the quote engine, records `quote_observation_decision`, constructs the native quote plan, performs admission and preflight, creates the post-only entry, records `entry_submit`, submits through NT, and records the quote event timestamp plus a local clock timestamp in the exposure ledger.
- `app/lattice_live.py:3335-3349`: `on_order_submitted` and `on_order_accepted` consume NT lifecycle events. The receipt records the order identity, but does not add a separate local decision/command/ACK timestamp field.
- `app/lattice_live.py:3351-3410`: `on_order_filled` consumes native fill events and routes them to the attribution bridge and lifecycle state.
- `app/lattice_live.py:3411-3501`: terminal/rejection callbacks classify the native order and may request flattening only after the required terminal state.
- `app/lattice_live.py:3503-3553`: flatten readiness and the reduce-only flatten command use native cache/position facts, then submit through NT.
- `app/lattice_live.py:684-694`: `observe_maker_exposure_event` forwards native event timestamps and a local timestamp to the native exposure ledger.

The native Stage2/Stage3 slot path present in the worktree is:

```text
Python caller / quote state
  -> PyO3 MakerQuoteSlots.set_desired(...)
  -> Rust QuoteSlots.set_desired(...)
  -> PyO3 MakerQuoteSlots.commands(now)
  -> Rust QuoteSlots.commands(native_now_ns)
  -> Command::Submit or Command::Cancel
  -> Python caller dispatches the command to the native order API
  -> register_issued(order_id)
  -> observe(ACKNOWLEDGED | PARTIAL_FILL | TERMINAL | ...)
```

Native/PyO3 ownership is explicit in:

- `crates/lattice-adapter/src/maker_quote_state.rs:133-171`: desired quote and generation input.
- `crates/lattice-adapter/src/maker_quote_state.rs:187-279`: caller-supplied native clock, pacing, slot reservation, and `Command` generation. The clock is used for state-machine ordering and pacing; this code does not record a command timestamp in a receipt.
- `crates/lattice-adapter/src/maker_quote_state.rs:281-312`: issued native order ID registration.
- `crates/lattice-adapter/src/maker_quote_state.rs:324-382`: exact-ID native observations and ACK/terminal/unknown state transitions.
- `crates/lattice-py/src/maker_slots.rs:40-117`: PyO3 desired-state and command wire. `commands(now)` forwards `now` to Rust and returns command dictionaries; it does not timestamp the Python call or command dispatch.
- `crates/lattice-py/src/maker_slots.rs:120-155`: PyO3 order-ID registration and observation wire.

The current lifecycle implementation in `app/lattice_live.py` remains the canonical runtime caller. The native slot binding is not evidence that a continuous Stage2/Stage3 runtime was activated.

## Timestamp Inventory

The following timestamp classes actually exist in current source or checked-in evidence:

| Stage | Existing field/source | What it proves | Current limitation |
|---|---|---|---|
| Market event | `QuoteTick.ts_event` and `QuoteTick.ts_init`; recorded in `quote_observation_decision` | The NT event payload timestamp and initialization timestamp reached the Python callback | Not a callback-entry wall-clock timestamp; no paired decision timestamp is emitted |
| Native quote diagnostics | Rust `live_quote` tracks `ts_event_ns`, monotonicity, same-time updates, and diagnostics | Quote observation ordering and timestamp classification | It is not an event-to-decision duration measurement |
| Decision | `quote_observation_decision` with `decision`, `ts_event`, and `ts_init`; later `native_quote_plan` / `portfolio_admission` records | Decision/result facts and native owner boundaries | No `decision_at_ns` or equivalent local timestamp is attached to the decision record |
| Command construction | `entry_submit` / `flatten_submit` receipt events; native `QuoteSlots.commands(native_now_ns)` returns `Submit`/`Cancel` | Command intent, order fields, and native slot transition | No command-dispatch timestamp is serialized; `native_now_ns` is an input to the Rust state machine, not a recorded runtime receipt field |
| Exposure ledger | `MakerExposureLedger.submit(..., ts_event_ns, ts_local_ns)` and `accept/fill/terminal(..., event.ts_event, local_ns)` | Native event timestamp plus a local timestamp are available to the measurement-only ledger | The checked-in receipts do not expose a complete per-order event/decision/command/ACK tuple or a validated latency report |
| Submit event | NT `OrderSubmitted.ts_event`; raw lifecycle logs in `evidence/Order-Enabled-Testnet-E2E-20261009.json` | Native submit lifecycle event occurred | No paired command timestamp in the receipt |
| ACK/accept event | NT `OrderAccepted.ts_event`; raw lifecycle logs and `order_accepted` receipt event | Native acceptance/ACK occurred for the order | No paired command timestamp and no end-to-end timing classification |
| Fill/terminal event | NT `OrderFilled`, `OrderCanceled`, `OrderExpired`, `OrderRejected`, or `OrderDenied` `ts_event` | Native lifecycle outcome | Fill/terminal time is not an ACK latency measurement |
| Readback | `requested_at_ns`, `received_at_ns`, `snapshot_at_ns`, and `captured_at_ns` in native readback receipts | Readback request/response and snapshot timing | Readback is a separate reconciliation operation, not the maker event-to-ACK path |

### Concrete existing receipt

`evidence/Order-Enabled-Testnet-E2E-20261009.json` contains raw native order events for one ETHUSDT entry:

- `OrderSubmitted.ts_event`: `1791522824034034451`
- `OrderAccepted.ts_event`: `1791522824069000000`
- `OrderCanceled.ts_event`: `1791522860180000000`
- `orders_submitted`: `1`
- `runner_exit_code`: `1`
- Status: `FAIL_CLOSED_TESTNET_ORDER_E2E_CANCEL_TERMINAL_LIVENESS`

These are real lifecycle timestamps and status facts. They are intentionally not converted into a latency result because the receipt does not contain the corresponding quote-event timestamp, decision timestamp, command-dispatch timestamp, or a validated same-clock attribution for each boundary.

`evidence/Quote-Gate-Calibration-Testnet.json` contains real observation counts and quote timestamp classifications, including `quote_observation_decision`, `native_quote_blocked`, and `timestamp_decisions`. It contains no order command or ACK timing chain.

The read-only runtime receipt `evidence/Canonical-Zero-Position-Termination-20261009.json` contains real process elapsed time and native readback fields, but records `orders_submitted: 0` and `order_lifecycle: NOT_RUN`. It cannot be used as maker command/ACK performance evidence.

## Workload Contract

A future performance run must state the workload before execution and preserve the existing safety contract:

- Input event type: native NT `QuoteTick`, retaining `instrument_id`, `ts_event`, `ts_init`, bid/ask prices, and bid/ask sizes.
- Symbol scope: explicit configured symbols; no fallback symbol and no hidden cross-symbol aggregation.
- Quote owner: existing native quote engine and native signal/risk/admission owners. Python may orchestrate and serialize receipts; it must not add a second quote or risk formula.
- Decision path: `observe_tick` followed by the existing native plan, signal, portfolio, venue-rule, and preflight checks in `app/lattice_live.py`.
- Command semantics: normal entry is `LIMIT`, `post_only=True`, `reduce_only=False`; replacement requires the existing terminal/ACK discipline. Flatten is a separate `MARKET`, `reduce_only=True` exception and must not be mixed into entry measurements.
- Native slot semantics: bounded slots, strictly increasing generations, globally unique native order IDs, caller-supplied native clock, pacing, no replacement before native terminal state, and sticky unknown state until authoritative reconciliation.
- ACK definition: the native order lifecycle `OrderAccepted` event for the exact client order ID. A Python method return, an order ID allocation, a cache lookup, or an enqueue result is not an ACK.
- Data/runtime boundary: local Rust/PyO3 tests, read-only NT callbacks, and order-enabled Testnet receipts remain separate evidence classes.
- Safety: order gate remains closed unless separately authorized; unknown state, incomplete metadata, missing readback, or failed lifecycle classification remains fail-closed.

For a valid end-to-end timing cohort, the runtime receipt would need to preserve, per exact order identity and on a demonstrably comparable clock, at least:

```text
quote_event_ts
callback_entry_ts
decision_ts
command_constructed_ts
command_dispatched_ts
order_submitted_ts
order_accepted_ack_ts
terminal_ts (when applicable)
```

The current receipt schema does not provide this complete set. This list is a future evidence requirement, not a claim that the fields already exist.

## Reproducible Commands

Run from `/root/lattice-native-integration`.

### Existing native maker-state tests

```bash
cargo test -p lattice-adapter --test maker_quote_state
cargo test -p lattice-adapter --test maker_batch_risk
```

Observed in this Stage7 audit:

- `maker_quote_state`: exit `0`, 14 tests passed.
- `maker_batch_risk`: exit `0`, 7 tests passed.

These are deterministic native state/contract tests. They exercise generated commands, generation fences, pacing, ACK/terminal transitions, and batch admission. They do not measure runtime latency and do not prove a live Python/NT event-to-ACK path.

### Existing Python binding tests

```bash
pytest -q tests/test_maker_slots_binding.py tests/test_maker_batch_binding.py
```

Observed in this Stage7 audit: the shell returned exit `127` because `pytest` is not installed or available on `PATH`. No package was installed and no alternate benchmark or surrogate was created.

### Existing local application checks

```bash
python -m compileall -q app crates  # only meaningful for Python files under app; Rust is checked by cargo
python app/lattice_live.py --help
```

The canonical network/order-enabled lifecycle command is documented by existing receipts, for example:

```bash
.venv-nt-wheel/bin/python app/lattice_live.py \
  --config config/testnet.json \
  --run-order-lifecycle \
  --terminate-on-lifecycle-terminal
```

This command is included only to identify the existing canonical caller. It is not an instruction to run a network or order-enabled phase in Stage7, and no such run was performed for this document.

### Benchmark inventory result

No project-owned Criterion bench, `[[bench]]` target, `cargo bench` command, `pytest-benchmark` test, `pyperf` runner, or other offline performance benchmark entry point was found under the tracked project sources. The only benchmark matches discovered were dependency/site-package material outside the project benchmark surface. Therefore no offline performance benchmark was run and no surrogate benchmark was introduced.

## Missing End-to-End Evidence

The following gaps prevent a performance claim:

1. Stage2 continuous native slot activation has not been verified through the canonical NT runtime.
2. Stage3 batch risk activation has not been verified through the canonical NT runtime.
3. No current receipt binds one QuoteTick to one quote decision, one command dispatch, one exact native order ID, and its `OrderAccepted` ACK with all timestamps present.
4. The existing `QuoteSlots.commands(now)` clock input is not serialized as a command timestamp, and the Python binding does not timestamp the call/dispatch boundary.
5. Existing NT `OrderSubmitted.ts_event` and `OrderAccepted.ts_event` values are lifecycle timestamps, but there is no validated same-clock command timestamp in the receipt to pair with them.
6. Existing readback `requested_at_ns`/`received_at_ns` fields measure readback operations, not event-to-decision-to-command-to-ACK performance.
7. Existing order-enabled evidence is bounded and fail-closed; the cited E2E receipt has one accepted then canceled order and does not establish continuous maker behavior.
8. Existing read-only evidence has `orders_submitted: 0` or `order_lifecycle: NOT_RUN` and cannot stand in for maker ACK performance.
9. No reproducible offline benchmark exists in the repository, so there is no runtime measurement result to report.

**Gate result:** `PERFORMANCE_BASELINE_PREPARATION_ONLY`; `PERFORMANCE_CLAIM_UNVALIDATED`; `STAGE2_ACTIVATION_UNVERIFIED`; `STAGE3_ACTIVATION_UNVERIFIED`; `END_TO_END_EVENT_DECISION_COMMAND_ACK_EVIDENCE_MISSING`.
