# M1a canonical Production observation — NOT CLOSED

Code revision efa2f7669d9e63d95fb2a39c408288ca476f34d8. User authorizes read-only Production facts, no orders before safety closure.

Executed unchanged canonical CLI:
.venv-nt-wheel/bin/python app/lattice_live.py --config config/production.json --run-data-only --verify-native-readback

Actual exit0, status PASS_PRODUCTION_NATIVE_READBACK_CAPABILITY, environmentPRODUCTION, endpointhttps://fapi.binance.com, orders_submitted0, trading_enabledfalse. Registered native execution client true. Native pre-entry and terminal signed exact-scope receipts present with original request/receive clocks, errors[]/partial_reasons[],30 configured symbols each clean. Market callbacks quote3157/book488/trade170. node disposal observed. Logs /root/lattice-m1a-production-readback.log; structured /root/lattice-m1a-production-readback-receipt.json.

Boundary: Explicit30-symbol orders/positions remote receipts NOT full-account financing completeness; same-node native remote queries NOT independent connection. acceptance.independent_remote_readbackfalse retained. Receipt nested PASS_TESTNET_NATIVE_REMOTE_READBACK is legacy classifier, not asserted venue; explicit PRODUCTION endpoint/native routing evidence retained separately. No fresh run silently upgraded by label. No real entry/fill lifecycle.

Native source/API findings:
- futures/execution.rs create_account_state_from native AccountState preserves available_balance/total_initial_margin/total_margin_balance exact Decimal strings; typed balances and reported crossmargin per asset already produced.
- python/instruments.rs load_binance_financing_facts currently creates fresh client, sequential account/positions/openorders returns explicit SEQUENTIAL_RAW_ROWS_NOT_ATOMIC. It is NOT eligible as canonical same-owner producer; not invoked for this observation.
- existing DataClient custom request reuse shown funding route; full financing request must reuse existing execution HTTP/account identity/reconciliation generation so no duplicate state owner. Adding scope booleans on evaluator would not prove coverage.
- app _opening_financing_facts still failclosed; no final trusted economics producer wired. This observation does not change it.

Selected next implementation contract: execution-owned signed account-before→all-account positions/openorders→account-after, exact per-request IDs/times and immutable account identity from core; reject changed financial state, unknown account mode/multiasset semantics, missing native generation/reservation coverage or margin contract. Sequential consistency proof is bounded stability, not atomic remote guarantee; runtime request spans/freshness must be enforced native. Same cache generation and original reservation owner feed final admission; no Python money arithmetic or fabricated proof. Need native wire extension and frozen build before dispatch admission can consume. External cashflow needed for M1b separately, do not call funding external flow or delay M1a source work with it.

Coding delegate readiness: installed standalone Codex CLI, login status Not logged in. No secrets copied or auth bypass. No substitution with other coding agent. This operational blocker does not waive Hermes responsibility but coding delegation cannot currently run.

M1a status PARTIAL: source API present, trusted financing wire/caller/loaded runtime absent. M1b NOT_STARTED under serial acceptance order. Production order gate remains closed. Current installed hashes unchanged. This is first actual current-cycle Production native readback observation, not M1a whole-chain acceptance.
