# Testnet revalidation — blocked before remote actions

Date: 2026-10-11

## Result

Status: `BLOCKED_NOT_CONFIGURED / FAIL_CLOSED`

This revalidation did not perform a signed readback, residual-order cancel, or new Testnet order run. The order gate remained closed because the current canonical Testnet configuration is disabled and the required environment variables are absent.

## Preconditions observed

- `config/testnet.json` exists with mode `0600`.
- `trading_enabled=false`.
- `BINANCE_TESTNET_API_KEY`: absent.
- `BINANCE_TESTNET_API_SECRET`: absent.
- `LATTICE_REDIS_PASSWORD`: absent.
- No `lattice_live`, readback, or Redis probe process was running when checked.
- The config contains `${...}` credential references, while `load_config()` currently validates non-empty strings but does not expand environment references. This must be resolved before treating a signed request as executable; no credential values were read or printed.

## LTC residual state

No new remote state was obtained in this turn.

The latest available historical receipt remains:

- client order: `O-20261011-051751-001-001-5`
- venue order: `1594985377`
- instrument: `LTCUSDT-PERP.BINANCE`
- side/type: `BUY LIMIT GTC`
- price/quantity: `63.53 / 0.079`
- filled: `0.000`
- historical local Cache open orders: `1`
- historical positions: `0`
- historical terminal state: `NONZERO`
- historical cleanup classification: `BLOCKED_NO_CANONICAL_SCOPED_RECOVERY_MODE`

The repository contains no verified dedicated recovery command implementing this required sequence:

`exact remote-order adoption -> native cached-order cancel -> independent signed readback`

The canonical lifecycle has `external_order_claims` wiring at `app/lattice_live.py:2771`, but that is not evidence of a safe, independently executable historical-order recovery entrypoint. No REST path, broad cancellation, second owner, or guessed payload was used.

## Stop diagnosis boundary

The historical LTC order process recorded `SubmitOrder -> OrderSubmitted -> OrderAccepted` and then ended without an LTC cancel or stop event. Its external timeout (`180s`, exit `124`) does not prove that managed stop ran or that a cancel was rejected.

The later external-order materialization and stop messages came from a separate DATA-ONLY readback node. They cannot be attributed to the incident order node.

Current source ownership is:

- `on_market_exit()` / `on_stop()`: NT lifecycle stop callbacks.
- `_drain_owned_residual()`: cancels only orders present in the current NT Cache and scoped to the current strategy.
- `post_market_exit()`: reports nonzero Cache state but does not adopt an unknown remote order.
- vendor NT reconciliation owns native external-order reconciliation, but no verified project recovery caller was found.

The incident strategy did receive OrderAccepted for this order. Whether its stop path ran and why cancellation did not complete remain unproven. The independently observed project gap is the absence of a verified exact historical-order recovery caller; this gap must not be presented as the proven cause of the original stop incident.

## New order phase

Not run. The configured order gate is closed, credentials are unavailable, and no fresh signed preflight exists. Consequently there is no new evidence for:

- submitted/accepted/canceled lifecycle;
- any fill;
- inventory update;
- reduce-only flatten;
- autonomous stop and residual drain;
- independent terminal readback;
- Redis persistence or cold-start restoration in this run.

The previous historical observation remains separate: seven orders had submitted/accepted/canceled events, zero fills, and an externally timed-out runner. It cannot be reused as the current revalidation run.

## 17-scenario status

No new runtime trace was produced. The statuses below describe the current evidence boundary, not a completed simulation:

1. Market reception — `NOT_RUN` in this revalidation; historical evidence only.
2. NT Cache — `NOT_RUN`; historical/cache source evidence only.
3. Redis persistence — `BLOCKED_NOT_CONFIGURED`; no Redis credential and no write/restart cycle.
4. Strategy `on_quote` — `NOT_RUN`.
5. MMRS/GLFT quote generation — `NOT_RUN` in a live runner; configured initial parameters are not runtime evidence.
6. Quote gates — `NOT_RUN` in a live runner.
7. Entry gate — `NOT_RUN`; no fresh signed preflight.
8. Portfolio admission — `NOT_RUN`.
9. Order construction — `NOT_RUN`.
10. Order submission — `NOT_RUN`.
11. Order lifecycle — `NOT_RUN` in this revalidation; prior seven-order receipt remains historical partial evidence.
12. Inventory update — `NOT_EXERCISED`; no fill.
13. Reduce-only flatten — `NOT_EXERCISED`; no nonzero position.
14. Terminal determination — `NOT_RUN`; no current remote readback.
15. Managed stop — `NOT_RUN` in this revalidation; historical incident stop entry remains unproven.
16. Independent signed readback — `NOT_RUN` in this revalidation; historical LTC state was nonzero.
17. Cold-start recovery — `NOT_RUN` in this revalidation; historical Redis evidence covered initialization and canceled-order restoration, not open-order/nonzero-position recovery.

## Current source and artifact identity

- Git HEAD: `625d4b11f868027e708c344e611909819d7bc087`
- `app/lattice_live.py` SHA-256: `bd9f4785a39cb11713fadf2af994e4d98ee0566a0fe573c9f02bebdb6f1a48cc`
- `tests/test_canonical_entrypoint.py` SHA-256: `3663e60825274417137b0b0ec9d422f7a7743644a776288d91ba983b1f61cb97`
- `target/release/lattice_py.so` SHA-256: `b752462d383df436f38936ad404c2ed635753e93c27bc1e12d3776512b76084a`

These are current workspace observations. They do not rebind the historical order run to the current dirty source or artifact.

## Changed files and verification

Only this report is added by this revalidation. Existing dirty files and old evidence were not staged or changed.

Verification performed:

- current source, test, config, runner, recovery references, process state, and historical receipts inspected;
- credential presence checked by variable name only;
- no venue write, no REST cleanup, no Redis write, and no order-enabled process started;
- report scope is limited to the observed blocker and historical evidence boundary.

The full lifecycle and 17-scenario acceptance remain `BLOCKED`, not `PASS`.
