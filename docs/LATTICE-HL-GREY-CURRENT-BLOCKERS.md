# HL grey rollout: current implementation boundary

Baseline parent: 27deb1477644e5336c83b0f33f96e0ae173fef76.
Plan: .hermes/plans/2026-10-14_132830-lattice-hl-grey-rollout.md.

## Verified baseline

Exact project interpreter imports canonical NT native SHA256 b8f963592c276e76ccc1ff94631d116295d0d49f14dfff83c60becc4515fe395 and Lattice native SHA256 6074a84bfbf92e882d5bfe85bac2c730be88181c86a08abab0d73371e319116d. Loaded exports include LiveGlftQuote, maker_inventory_decision, maker_ladder_plan and MakerQuoteSlots. This is loaded-API evidence, not source/native parity or live acceptance. Production trading_enabled was false. No remote call was made in this slice.

## Current caller facts

- app/lattice_live.py _continuous_reconcile_quote constructs BUY/SELL level 0 only. Native ladder API exists but is not called here.
- Initial PRE_ENTRY is consumed once and then permits owned state; this is already wired and must not be reimplemented.
- Current Rust/PyO3 search does not expose a target-vol scalar runtime decision. Introducing it in Python would create a second math owner; a Rust/typed-wire delta is needed.
- maker_inventory_decision accepts target/soft-band/hard bounds, weights, gross cap and side budgets. maker_ladder_plan accepts side USDT budgets and explicit weighted distance levels. Existing APIs can be reused, but production budget inputs/weights must not be invented from inventory_base_quantity.
- Existing native slots and close worktree files predate this slice. They need audit before editing or committing; source files are not proof the loaded artifact contains them.
- Historical native blocker document references 143a681 and remains historical: funding API, managed-exit terminal semantics and Hedge close still require current-runtime verification before promotion.

## First implemented correction

The level-0 caller previously used max(inventory_base_quantity, venue_quantity_floor), increasing intended risk to meet minimum notional. It now omits below-minimum candidates and clears desired state for missing decisions. Existing reservations remain until terminal callback; no Python order owner, signal math, vendor or wire change is introduced. The GLFT inventory normalization denominator is unchanged.

RED: local callback regression observed two submissions at quantity 0.020 although intention was 0.010 and minimum notional 2. GREEN: below-minimum produces no submissions. Additional regression checks existing quotes receive cancel intent and reservations remain pending terminal observation.

## Next exact dependencies

1. Complete local full-suite verification for minimum omission; retain any failure without claiming PASS.
2. Audit loaded existing native sizing and slots against dirty source; define USDT budget producer and declarative ladder settings without changing runtime control config.
3. Target-vol shadow requires a named Rust calculation API and new PyO3 fields: record exact proposed schema before changing the prohibited wire seam. Approved plan clause 9 explicitly requires a separate seam authorization. Keep this stage BLOCKED_WIRE_SCOPE, not silently implement scalar in Python.
4. Hedge passive-close intent similarly needs position identity/pending close accounting through the native slot contract. Existing source-only close module is not proof of loaded caller support.
5. No Production order run until separate authorization and fresh signed preflight. No Testnet substitute, REST cleanup or forced fill.

All results in this slice are LOCAL. Three-level caller, dynamic budget integration, passive close, batch HTTP transport, real ACK cohort and Production lifecycle remain unproven. Stage1 overall is PARTIAL; the minimum-omission correction alone is not Stage1 completion.
