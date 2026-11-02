# M1d native quota cost wire request — pending approval

Owner: existing nautilus_network RateLimiter, called by existing Binance futures raw HTTP client. No Python limiter and no parallel transport.

Verified source: `crates/network/src/http/client.rs:212` accepts keys only; `crates/network/src/ratelimiter/mod.rs:302` plans each occurrence with a unit GCRA test, no explicit weighted-cost contract. Repeated keys must not be used as an unofficial weighted API: they lack explicit per-request cost/capacity validation. Binance `batch_request_method` currently passes a boolean-derived key list, without independent request-weight/order-count costs. These source observations are not loaded/runtime quota evidence.

Requested narrow native extension:

1. Add an explicit per-key nonzero cost acquisition API beside existing unit-key API, keeping existing callers compatible. Acquire all request/order interval budgets atomically across shared limiters; reject impossible costs rather than waiting forever. Do not consume one budget when another denies.
2. Thread cost-bearing requests through HttpClient into this owner, without signing/logging changes.
3. Binance computes separate endpoint request-weight and order-interval costs from audited venue policy, keyed by actual method/path and batch size. Submit/cancel have different semantics; do not infer costs from group count or arbitrarily set weight=1.
4. Existing selective header capture may expose Binance usage headers for diagnostics; authoritative limiter feedback requires its own native reconciliation contract and is not implicitly approved.

Affected modules: vendor NT `crates/network/src/ratelimiter/mod.rs`, `crates/network/src/http/client.rs`, `crates/adapters/binance/src/futures/http/client.rs`; tests for both-budget atomicity, >capacity rejection, concurrent shared request/account owners and no double debit.

Scope needs approval: cross-module native control API, not a read-only getter. No vendor files modified for this request. Canonical caller batching implemented separately in 4a5af90/684e000; quota and actual venue HTTP evidence remain PARTIAL. Build only after approved source changes and focused tests freeze; parent sole wheel builder.
