# Production TradFi preparation — PARTIAL

Production account Hedge switching remains an operator action. No confirmation was received. No fresh signed account-mode query or Production order run occurred in this task. Historical NETTING evidence is not a current query. Production config remains unchanged, trading disabled, expected_position_mode HEDGE, 10 crypto instruments.

Public Binance fapi exchangeInfo returned 217 TRADIFI_PERPETUAL/TRADING instruments. Thirty candidates and Decimal quantity calculations are recorded in PRODUCTION-TRADFI30-PROPOSAL-20261011.json. They are proposals, not installed configuration or native admission evidence. Quantities use venue MIN_NOTIONAL and LOT_SIZE with bid × 0.995 as a public snapshot price floor. Fresh native price/rule validation remains required before submission. Regional ETF/ADR exposures do not prove direct local-exchange listings or independent venue session hours.

Fresh public bid review: LINKUSDT 0.39 × 12.932 = 5.04348 USDT; LTCUSDT 0.079 × 63.46 = 5.01334; BCHUSDT 0.019 × 277.94 = 5.28086. All three have MIN_NOTIONAL 20 and fail notional while passing quantity step. Private quantities were not modified.

Test debt repair changes only tests: dedicated synthetic credential fixture, exact BTC/ETH scope and quantities, symbol-specific uncalibrated provenance, and CLI-equivalent app import path. No test was deleted or skipped. Operational Testnet config and environment credentials are no longer dependencies of this test module. Existing assertions remain.

Initial reproduction: tests/test_canonical_entrypoint.py 139 passed / 27 failed. An intermediate repair revealed exact-scope, provenance and quantity-map defects in the old fixtures; these were fixed in tests without weakening the application validator. Final command: .venv-nt-wheel/bin/python -m pytest -q tests/test_canonical_entrypoint.py tests/test_canonical_binance_environment.py tests/test_config_environment.py --tb=short. Result: 183 passed in 14.55s, exit 0. This is local regression evidence only, not a full repository or venue lifecycle PASS.

All requested live nodes are NOT_RUN in this task: market reception, NT Cache, Redis persistence, on_quote, MMRS quotes, quote gate, entry gate, portfolio admission, construction, submission, order lifecycle, inventory update, flatten, terminal predicate, stop, independent readback, cold restart recovery. No node logs were fabricated or promoted from the earlier 10-crypto readonly run.

Further source prerequisite: Production order-enabled execution still encounters the existing TESTNET-only loader/caller guards. Account switching alone does not remove them. Redis persistence and loaded adapter TradFi parsing require canonical verification before claiming the requested full-chain acceptance. Caller timing, wire, shutdown, vendor, model calibration and artifacts remain untouched.

Boundaries: no signed REST bypass, no orders, no account-mode mutation, no credential logging, no private config changes, no artifact rollback, historical evidence preserved. Pre-existing dirty test edits are preserved by a scoped index patch.
