# Commission source / runtime boundary

Source frozen at parent `b7ccc19` and NT `ecf616dce1`.
This document does not authorize network activity or trading.

## Implemented source chain

- Existing signed Binance symbol commission query returns an observation retaining exact/fallback source, response symbol validation, native receive time, environment/product, and an immutable per-execution-owner local binding.
- Binding identifies the configured NT account namespace and client lifetime. It does NOT prove an exchange UID or cross-client account identity.
- The observation is attached to the native instrument after the existing parser. Fallback remains distinguishable and cannot satisfy authenticated readiness.
- Execution owner checks exact fee fields, native instrument/Cache equality, account binding and explicit freshness policy. Normal opening single/list submission rechecks readiness; reduce-only cleanup is not blocked by an opening-only fee gate.
- Native preflight completion samples each exact registered receipt client, not a venue/default owner's result copied to other clients. Session, scope, request/generation, observation time and exact commission metadata are retained in the existing receipt path.
- Canonical quote/plan reuse and final opening dispatch consume that native receipt, rejecting missing/stale/mismatched evidence. Fee failure withdraws opening and permits fresh GLFT-based close planning through the unchanged Position/capacity/final-risk gates.

## Explicit policy and remaining boundaries

`runtime.commission_max_age_ns` is an optional positive integer schema field without a default. No value was inserted into actual Production configuration. Missing freshness policy remains fail-closed; it is not silently borrowed from quote/account/volatility horizons.

Source/API, compiled tests, installed wheel, canonical runtime and signed venue evidence are separate. Before promotion, verify frozen inputs, the new wheel's installed native hash/API, and full regression. The previously installed wheel does not yet support the new provider keyword.

Income history completeness and historical equity simultaneity are independent obligations. This change does not set `no_inflight_proof` or `no_late_arrivals_proof`, and cannot upgrade Production readiness.

## Local evidence before wheel promotion

- Native Binance commission test filter: 22 passed, exit 0 (`runtime/evidence/commission-frozen-tests.log`).
- Native source check with Python and test features: exit 0 (`runtime/evidence/commission-final-owner-source.log`).
- Python commissioning/funding targeted cohort: 170 passed (local caller seams and real native instrument objects, not authenticated venue evidence).
- Last full Python run before wheel promotion: 1572 passed, 5 failed, 422 subtests passed, exit 1 (`runtime/evidence/commission-before-wheel-python.log`). All five reported failures were the installed provider rejecting `commission_max_age_ns`; this remains a failed gate until a new wheel is actually installed and tested.
- Execution routing unit regression and wheel promotion remain pending; do not infer completion from this document.
