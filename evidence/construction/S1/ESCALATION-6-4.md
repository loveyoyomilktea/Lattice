# S1 escalation under construction plan section 6.4

Affected path: continuous-account-cut readiness and Production lifecycle dependent on it. Q0 remains closed; no real venue requests or exposure created this session. S1 has not reached SOURCE_LOCAL_ACCEPTED; S2 independent source slices are not a stage exit.

Verified architecture-internal attempt:
1. Original NT Cache owner retains signed financing publication, exact account_fact_epoch and original producer receipt. fd0497a618 limits an unassociated market-metadata exception. Actual RED then 7 tests passed; full Cache443passed2ignored. Account/order/unknown mutations invalidate baseline.
2. Original QueryAccount -> existing HTTP governor -> bounded income interval is wired; interval/fetch response completeness is distinct from remote gap-free coverage. No new transport or ledger.
3. Original native protection checkpoint supplies persistent inclusive watermark, original MMRS risk history, async original Redis worker and version confirmation. All are source-wired, B1 remains pending.

Concrete API/behavior counterexamples:
- BinanceFuturesAccountUpdateMsg carries event_time/transaction_time, no gap-free account sequence. balance_change excludes PnL/commission. Original ExecutionIngressReceipt certifies local producer only, not remote transport.
- common/cache/mutation_tests account_fact_cut_v1 unproven account/order/unknown cases pass by refusing continuation; epoch validity cannot establish cumulative adverse debit after a fill.
- Original Order identity gate rejects duplicate trade_id; LiveNode recent-fill ownership is committed after application. Independently accumulating fee in a new cut before that ownership decision can double count. A new identity map would duplicate an owner.
- Actual NT income publication sets atomic_snapshot=false, no_inflight_proof=false, no_late_arrivals_proof=false. Consumer test complete-response-without-coverage confirms refusal; no rows-count/response-complete heuristic repairs this.

Smallest extension for decision: extend original NT AccountState/income owner with one authoritative accepted-event prefix and persist its cut/watermark alongside the original protection checkpoint. Feed only events accepted by original execution identity gate; uncertain transport/reconnect/account flow closes prefix. A venue-backed classified historical reconciliation contract is still required to reopen a broken prefix; present timestamps/REST response_complete cannot prove it. No second ledger, duplicate fill owner, relaxed freshness, or fabricated continuity token is proposed.

Decision required: approve this bounded original-NT-account-owner semantic extension and its explicit evidence boundary, or revise the continuous admissibility requirement. Until decision, only the affected real path is stopped, no Q1-Q4 activation and no dependent stage exit may be promoted. Other independent source checks remain valid. This is plan6.4, not a compile/test/permission-wait failure.

Evidence reference: /root/.hermes/cache/delegation/subagent-summary-0-20261021_192853_864776.txt; evidence/construction/S1/account-cut/{red2,green2,cache-regression}.log; income-watermark/{coverage-regression,scope-controls}.log.
