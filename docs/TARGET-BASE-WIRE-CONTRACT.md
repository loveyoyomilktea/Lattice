# Target BASE wire contract

The existing TargetInventory owns both compatibility quote intents and BASE intents in the same bounded slots. `unit(symbol)` is explicit. No position/pending ledger was added.

- TargetIntent remains QUOTE_NOTIONAL compatibility wire.
- TargetIntentBase exposes target_base/lower_base/upper_base exact signed Decimal strings.
- ingest_base stores BASE without pre-converting at ingest time.
- active_base reads BASE; quote active/adapt refuse BASE.
- adapt_base_observed receives a fresh decision price and checked native multiplication produces the quote InventoryConfig required by existing MMRS sizing. Python does not perform unit arithmetic.
- transition history, identity, epochs, observed exposure/pending gates remain the same native owner.
- canonical set_target accepts typed BASE fields; quote reconciliation and expiry use the explicit unit tag.

Evidence: native source harness18 passed. Loaded/canonical RED recorded in /root/lattice-base-caller-red.log, followed by new binding build/install and focused17 passed. Full Python1122 passed /266 subtests: /root/lattice-base-full-python.log. No lifecycle PASS is claimed.

Remaining gaps: permissions/quality/evidence fields in approved full target contract, safe membership handover, baseline-to-target mapping, and lifecycle runtime proof. Numeric calibration remains unapproved; no defaults selected.
