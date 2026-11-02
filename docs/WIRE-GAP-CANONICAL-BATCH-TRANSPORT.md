# M1d canonical batch transport gap

Current caller: `app/lattice_live.py::_continuous_drive_commands` → `drive_maker_slot_commands`.

Current behavior after 4a5af90 / 684e000: the canonical continuous driver collects current SUBMIT commands, registers identity/reservation and records exposure submit before the first transport. It calls `submit_prepared_maker_orders`, grouping by native instrument/strategy/position scope, up to five per group. It never synthesizes venue acceptance. Each group checks stop/protection permission; pre-entry freshness is checked before the first dispatch. CANCEL retains the existing exact-owned path even when submit-list capability is unavailable. Batch exceptions quarantine all prepared members and retain reservations. No single-order transport fallback in canonical execution.

Required minimal seam before migration:

- preserve cancellation ordering and synchronous callback visibility;
- collect all post-admission prepared orders for one bounded command round;
- register every callback identity before the first batch transport;
- retain reservations on partial/unknown failures;
- use loaded `Strategy.submit_order_list` only for normal post-only opening orders;
- use loaded `Strategy.cancel_orders` for exact owned IDs; `cancel_order_list` is absent from loaded NT rc4 and no replacement API is added here;
- record request weight and order-count quotas independently from audited native endpoint policy and actual response headers. The previously written weight=1 values were unverified and are withdrawn; group-size limits alone do not establish quota accounting.

Current evidence layers:

- source/API: Binance vendor source contains `/fapi/v1/batchOrders`, POST batch submit, DELETE batch cancel;
- typed wire: loaded Strategy has `submit_order_list=True`, `cancel_orders=True`, `cancel_order_list=False`;
- canonical caller: opening batch grouping wired locally, regression 971 passed / 266 subtests including actual loaded order types and callback scope; full structured final-dispatch evidence and native dual-quota accounting remain PARTIAL;
- loaded artifact: helper tests use loaded NT order/Strategy objects;
- runtime Binance HTTP: NOT PROVEN; no order request is sent in this stage.

Do not claim canonical migration until a RED regression observes the current caller and a GREEN test proves all preparation/registration precede first batch dispatch without altering stop/callback ownership. Do not call source endpoint tests runtime HTTP evidence.
