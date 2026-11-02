# Lattice Native Integration

Clean-room integration layer for pinned NautilusTrader, market-maker-rs, and microstructure-sim sources.

The project is intentionally thin:

```text
validated config
-> RuntimeUniverse
-> native admission
-> NT LiveNode/Data/Execution
-> native strategy callback
-> reconciliation/readback
```

Current phase: Testnet execution-client reconnect receipt PASS with the latest order-lifecycle stability attempt FAIL_CLOSED. NT runtime uses the pinned prebuilt `nautilus-trader==2.0.0rc4` wheel; the pinned NT source remains an audit/provenance input. The current full canonical read-only path observed live Strategy QuoteTick callbacks, and the reconnect receipt observed `CONNECTED -> DISCONNECTED -> CONNECTED` with subscription replay and order-book rebuild. The latest bounded two-cycle stability attempt completed cycle 1 with maker entry and reduce-only flatten, then canceled cycle 2 without a fill; it exited `1` and remains FAIL_CLOSED. The independent read-only readback was clean, but does not repair the failed stability gate. R1 current-head receipt rebind is complete; M10 HedgeCalculator is locally proven, M1 remains WIRED_PARTIAL, V4 remains BLOCKED, and legacy L59/L74 are historical script-contract audits only.

Order gate: CLOSED. A prior one-shot order authorization was consumed; no new order authorization is implied by this handoff.

Testnet read-only: PASS_TESTNET_RECEIPT_ONLY for execution-client market-stream reconnect. The receipt recorded zero orders, zero positions, zero fills, clean native reconciliation/readback, and exit code 0.

Testnet orders: latest stability attempt `FAIL_CLOSED`. Cycle 1 filled and flattened `0.0010 BTC`; cycle 2 entry was canceled without a fill, so the configured two-cycle cohort and post-flatten hold were not completed. The prior partial-fill receipt remains historical evidence. This does not prove complete long-duration stability, active-position recovery, profitability, or Production.

Production: NOT READY.

The project does not contain credentials. `config/testnet.json` and `config/production.json` are local-only files and must be created only after credential rotation and explicit authorization.
