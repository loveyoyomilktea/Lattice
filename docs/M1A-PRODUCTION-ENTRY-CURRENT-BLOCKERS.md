# Production dynamic-entry boundary

Scope: latest request authorizes real Production maker entry, dynamically sized from target and real funds, followed by owned reduce-only close. No fixture/mock acceptance and no configured fixed order quantities.

Source inspection at HEAD af2fc721e1a0135e91db8d338603681bf61c111d plus dirty caller:

- app/lattice_live.py run_order_lifecycle calls base_quantity_contract, then constructs entry_quantities from config order.base_qty_per_symbol. Current production.json still contains this legacy map and trading_enabled=false. It has no opening_policy, direction_baseline or explicit strategy_mode; omitted strategy_mode selects LEGACY.
- The CONTINUOUS_MAKER entrypoint sets native_caller_available=false and returns BLOCKED_CONTINUOUS_MAKER before node construction. Changing this flag alone would bypass the implementation gate.
- _opening_financing_facts explicitly raises authenticated margin/final permission wire pending. Native economic output alone is not authenticated permission.
- _observe_completed_direction constructs TargetRegimeOwner and reports direction_shadow with orders_authorized=false; search finds its definition but no invocation in the canonical market-data callbacks. Direction-to-target publication is not evidenced.
- measured single and grouped submission use the same Cache fence and venue-rule admission, but no final financing consumption/risk recomputation is connected there.
- on_market_exit enters the native managed-stop/close machinery. Its presence does not prove actual position stop-loss trigger, Hedge close wire semantics or filled-position terminal release for the requested dynamic strategy.

Decision: keep Production trading disabled during implementation; do not select legacy fixed-quantity entry or change readiness flags simply to obtain real nonempty data. Empty-account IM observation and rate 0.05 are narrower evidence than live permission.

Required dependency order: dynamic target producer and quantity-free canonical initialization; same-owner financing refresh and margin attribution; final single/batch native risk permission with reservation-generation validation; position protection/owned native close; fresh canonical signed preflight; one bounded Production observation with explicit actual order/fill/close/readback results. Provider errors require diagnosis and bounded fail-closed handling, not unbounded retries to force a fill.

This document is a source audit, not Production entry or M1a closure. No order was submitted for this audit. No credential, quantity or trading flag was changed.
