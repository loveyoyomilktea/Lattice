# Native opening sizing and ladder contract

Status: LOCAL_COMPONENTS_PASS; canonical caller integration and Testnet lifecycle not accepted.

Stage4 owner `maker_inventory::decide` allocates opening quantities using signed distance from target, soft/hard net boundaries and gross headroom. Price skew remains owned by existing MMRS GLFT/signals. Under Binance Hedge Mode ordinary SELL opens SHORT and cannot be labelled LONG reduction. Actual passive close-leg execution remains unverified.

Stage5 owner `maker_ladder::build_ladder` consumes explicit MMRS bid/ask bases, venue tick/step and per-side TOTAL budgets. Extra distance/weight levels round outward, merge tick collisions, omit infeasible venue minima and apply explicit spread cap. Zero side budget is valid and reports BudgetSuppressed. Checked Decimal arithmetic rejects extreme configuration instead of panic.

Wire: maker_inventory_decision(config,state,mid_price,budgets,step,min_qty,min_notional); maker_ladder_plan(config,levels). Decimal fields are strings. These functions are actual exports in target/release/lattice_py.so.

Verified: Rust inventory7, ladder10; actual release binding11. Cargo release build succeeded with existing vendor warnings. Local PASS does not establish orders, passive close-leg correctness, profitability or ongoing multi-level maker quoting.
