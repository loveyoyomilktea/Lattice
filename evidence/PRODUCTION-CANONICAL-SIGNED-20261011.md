# Production canonical signed authentication

Result: PASS_PRODUCTION_CANONICAL_SIGNED_READONLY. Order lifecycle and Production readiness remain NOT_RUN / NOT_READY.

## Change and ownership

Configuration TESTNET maps to NT BinanceEnvironment.TESTNET; PRODUCTION maps to NT BinanceEnvironment.LIVE. The environment/HTTP endpoint pair is checked fail-closed. Seven canonical metadata/data/execution configuration sites consume the selected native environment. The data-only entry accepts both environments; the minimal branch delegates WebSocket selection to NT instead of forcing the Testnet WebSocket. Production zero-position observation can route through the existing order caller with its order gate closed. Production order-enabled configuration remains rejected.

NT owns endpoint selection, request signing, LiveNode, execution client and native readback. No REST signing implementation, vendor change, quote parameter change, wire change, stop-race repair, credential edit, config edit or build/artifact rollback was performed. Existing dirty caller changes are excluded from the commit by applying only the before/after task patch to the index.

## One venue invocation

`.venv-nt-wheel/bin/python app/lattice_live.py --config config/production.json --run-data-only --verify-native-readback`

Executed once, starting 2026-10-11T12:47:08Z and disposing at 12:47:50Z. Runner exit 0; stderr empty; no external timeout. Data and execution logs report environment=Live. Execution client successfully queried account position mode and connected. No -2015 appears. Orders submitted: 0; trading_enabled=false.

Both PRE_ENTRY and TERMINAL native receipts have source BINANCE_FUTURES_SIGNED_HTTP, status COMPLETE, coverage_complete=true, reports_complete=true, errors null, empty query_failures, and exactly ten configured instruments. Each symbol has covered=true, no query_error, empty order/position reports and remote_zero_verified=true. Node event loop stopped and disposed. This is same-node native signed readback, not a second independent connection. The detached final receipt is preserved in PRODUCTION-CANONICAL-SIGNED-20261011.json.

Runtime configuration SHA256: ef748475e2866b5b89481d03655743d2b69714b560afe24356c80b31096cf895.
Exercised caller SHA256: eeabc1136a3d0716d46a63ef333dce2aa1be3beb27f48f66d45260dbaebb7235.
Exercised base Git revision: d0524e51dceda76cea51b11f069a26f9c348ad7a plus dirty task patch and pre-existing changes.
Final caller SHA256 after preserving early invalid-symbol validation: 9ce9a51baa95866555f8fb9110b12b115445b68fb38188ff69f379cebc1005cb. This local ordering correction was not rerun on venue; no second venue invocation occurred.
Raw redacted stdout: runtime/production-env-verification/nt.stdout.log; SHA256 71075ed0474194563dc9d659a75ac93f1a2e22af3c71ffc318361ea21ca09239. Process metadata and stderr live alongside it.

## Verification and limits

Initial regression: 5 failed, 1 passed (missing environment mapper and Production data-only rejection). Targeted final regression: 18 passed, including environment/config resolver tests and existing invalid-symbol fail-before-import guard. Seven adapter configuration sites are checked against both native environments. Compileall and git diff --check passed.

Broader final regression: 156 passed, 27 failed, exit 1. Twenty-four failures are absent BTCUSDT fixture overrides; three are missing renamed Testnet environment references. These are not a full-suite PASS. Logs: runtime/production-env-verification/pytest-final.log. The one environment-validation regression in the first broader run was fixed and passed its focused test. No unrelated fixture/private-config repair was included.

The account returned dual side position=false (NETTING) while production config declares HEDGE. Signed authentication passed; position-mode compatibility for order submission is unresolved. No account setting was changed. This does not prove trade permission, withdrawal disablement, IP allowlist contents, order acceptance, fills, quantity admission or Production readiness.

Nested comparator status labels retain legacy PASS_TESTNET_NATIVE_ENTRY_PREFLIGHT / PASS_TESTNET_NATIVE_REMOTE_READBACK strings. They are compatibility labels, not venue identity evidence; explicit top-level PRODUCTION, endpoint, NT Live logs and signed receipts establish this run's environment. Old evidence remains unchanged.

Correction to the prior configuration report: LINK 0.39, LTC 0.079 and BCH 0.019 were below their 20 USDT MIN_NOTIONAL at the prior public price snapshot (5.03997 / 5.01097 / 5.27991 USDT respectively). The previous all-quantities-pass statement was incorrect. Quantities were not changed in this read-only authentication task; they remain a separate order-admission blocker.
