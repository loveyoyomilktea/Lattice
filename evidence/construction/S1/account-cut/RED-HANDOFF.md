# ACCOUNT_FACT_CUT_V1 RED handoff

Status: tests written; parent-only Cargo execution pending. No production implementation changed.

Native base: 07639327cc.

Test source: vendor/nautilus-trader/crates/common/src/cache/mutation_tests.rs

Run from vendor/nautilus-trader (parent owns Cargo):

```sh
cargo test --offline --locked -p nautilus-common --lib account_fact_cut_v1 -- --nocapture
```

Expected behavior RED: test_account_fact_cut_v1_market_metadata_and_tick_preserve_baseline fails at the ACCOUNT_FACT_CUT_V1 expect with NOT_READY_DELTA_UNPROVEN. Its preceding assertions prove the account event and account/order/position snapshot are unchanged except ordinary generation. Ordinary generation must advance, and validate_financing_publication must remain invalidated.

Safety controls: unknown general write, identical AccountState application, order insertion, and failed opaque mutation attempt must all retain NOT_READY_DELTA_UNPROVEN. No synthetic events or external data required.

Discovery: add_quote does not advance ordinary state_generation in this base, so a quote-only test would not reproduce the reported rejection. add_instrument does advance it. The reproducer therefore uses an unassociated instrument metadata update followed by its quote tick on an owner with zero orders/positions.

ExecutionIngressReceipt.with_current compares execution producer generation, not cache state_generation; pure local market metadata does not invalidate that receipt. Preserve this API and its consumed/current checks. No independent ingress proof is necessary for this local-only vertical slice. A changed producer epoch remains unproven and must stay rejected.

Implementation direction after verified RED: introduce a typed account fact epoch captured in retained immutable baseline; default every existing advance_state_generation path to invalidate it, with an explicitly audited pure-market metadata path as the sole exception. Keep ordinary state_generation and reported publication validation intact. Do not admit account/order/position/reservation deltas. Restrict any metadata allowance to mutations whose effect cannot touch these cached facts; attached/in-use instrument metadata needs conservative treatment and follow-up regression coverage.

Local validation: rustfmt on the single test file completed (stable-channel warnings for nightly-only formatting options); git diff --check passed. Cargo intentionally not run by this subagent.
