# Target-inventory delivery: M0 owner and acceptance baseline

Authority: .hermes/plans/2026-10-15_190012-lattice-target-inventory-delivery.md, user approved. Initial HEAD180d181b946982302d893535d42f2c3644b54554. Pre-existing worktree identity manifest /tmp/lattice-target-inventory-m0-baseline.json (60 entries). No existing dirty source may be discarded or silently included.

## Owner mapping
- NT Cache/Portfolio/Execution: authoritative account/order/position data; missing mutation fence remains M1a, not replaced by callback counters.
- MMRS CircuitBreaker: single persistent protection state; protection_permission borrows it. M1b must create one lifetime-owned binding, not vendor demo per call.
- Rust maker_inventory: sole opening quantity owner; target/band will constrain its inputs in M2.
- Rust maker_close: exact leg/position reservations and terminal accounting, M1c.
- QuoteSlots/canonical command driver: same lifecycle and transport, M1d; no second runner.
- Proposed Rust target_inventory: decision intent only, M2; no direct order submissions.
- Manifest/RuntimeUniverse: current scope authority, bootstrapPaused; existing reference lookup preserved.
- SIM/economics and real funding: M7; approved funding patch is still unimplemented, not dropped.

## Old backlog mapping
Configuration and manifest safety retained; unfinished finaldispatch→M1a, protection→M1b, Hedgeclose→M1c, nativebatch→M1d. targetvol/inventory→M2, continuous single-direction cycle→M3, dynamic signal/daycoverage→M4, multisymbol/direction changes→M5, Production lifecycle→M6, funding/SIM/performance→M7, restart/oneweek→M8. Old IDs/evidence unchanged.

## Acceptance per milestone
M0: owner map plus baseline and unresolved parameter list; no claim complete artifact provenance yet.
M1: source/wire/caller/loaded separately; all safety paths failclosed; actual runtime observations recorded later at authorized M6.
M2: one intent reaches existing sizing/ladder/admission without duplicate risk math.
M3: first vertical canonical buy/reduce/invalidation/terminal cycle; local scenario explicitly local.
M4–M5: real callbacks drive intents; unknown/stale data not default neutral; no hidden future data or implicit risk increase.
M6: bounded authorized runtime evidence, no-fill/partial/full observations distinct, independent readback.
M7–M8: actual ledger/performance/recovery evidence and elapsed observation, no synthetic promotion.

## Immediate M1b slice
New protection_owner.rs + loaded tests; parent registers once and builds after source review. Policy daily-loss fraction converts against explicit baseline equity in checked Rust; native CircuitBreaker max_daily_loss is currency. Native millisecond clock contract explicit. No auto-reset or extra halt state. This slice alone does not close account freshness or live action/readback.

## Parameters still requiring explicit baseline freeze
Direction windows/weights/thresholds, target strength/band, entry pullback region, strategy invalidation/time stop, rate and ordinary/emergency exit policy. Existing approved hardcaps retained; no new parameters hidden in Rust. No real orders authorized by this baseline.
