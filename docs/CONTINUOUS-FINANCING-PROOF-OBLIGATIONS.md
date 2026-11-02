# Continuous financing proof obligations — S1

This is a source audit/implementation contract, not current readiness or a new account ledger. Native margin admission remains fail-closed until these obligations have actual caller/loaded evidence.

A direct WS available/initial/maintenance margin report is absent, but this does not establish architecture impossibility. Existing NT account/order/position/ingress owners can be extended with an immutable signed baseline and current proven fact prefix. Never weaken the old reported_financing_cut_json or financing_baseline generation test.

Candidate conservative envelope in existing financing_snapshot owner: subtract from original signed available balance a full gross initial-margin upper bound (long+short+identity-dedup open/inflight/pending/reservations including candidates, no netting), plus baseline-to-now cumulative adverse realized-loss/mark-loss/fee/funding/cashflow upper bounds. Never credit unrealized profit, closed margin releases or unknown external funds. Reuse original tier/leverage validation; price bounds must cover actual venue margin pricing, not just limit price. Deliberately over-reserving the baseline is acceptable only as an explicitly versioned policy, not by changing existing model units or inflating minimum order sizes.

Endpoints alone cannot prove cumulative loss: a losing round-trip can end with same net position/order snapshot but less wallet. Must use exact original native event history and detect purge/missing facts. Existing fee helpers may fallback; need original signed commission-rate provenance or explicit approved bound, not guessed fee constants. Expiry/TTL/reserve do not substitute for proof.

Concrete refusal predicates: NOT_READY_REALIZED_LOSS_COVERAGE, NOT_READY_FEE_BOUND, NOT_READY_FUNDING_CASH_COVERAGE, NOT_READY_PRICE_ENVELOPE, NOT_READY_MUTATION_COVERAGE, NOT_READY_INGRESS_PREFIX, NOT_READY_STREAM_GAP, NOT_READY_ORDER_IDENTITY, NOT_READY_HISTORY_COVERAGE, NOT_READY_MARGIN_MODEL. If coverage is proven but funds insufficient, return funding denial rather than NOT_READY.

Current work: preserve raw account facts and explicit zero values, implement bounded native interval fetching and protection persistence; these are dependencies, not evidence that continuous financing is complete. Any decision that requires missing new risk/fee/price policy must be surfaced under plan escalation rule, not hardcoded. No Production opening before full prerequisites.
