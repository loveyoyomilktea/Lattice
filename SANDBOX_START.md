# Canonical Sandbox execution boundary

Current construction: passive hedge close and gross convergence, 2026-10-24.
This file is not permission to start a run. Production remains disabled and quarantine is unchanged.

## Required operator input

Before execution, the user supplies the exact active-symbol set, simulated starting balance/risk budget and duration boundary. No reply or clarification timeout is not approval. Do not reuse historical SPY/100000 USDT parameters as current authorization.

Use only app.lattice_live, config/sandbox.json, .venv-nt-wheel/bin/python and target/release/lattice_py.so. Execution backend must be NT Sandbox; public market data remains the canonical NT Binance Data route. Do not start parallel instances or create a verification runner.

## Gates

- Frozen committed source; installed NT and Lattice source/artifact identity verified.
- Full Python and native gates passed against the loaded artifact.
- Exact active set and equity-derived policy budgets captured.
- Same-snapshot Target/e for price and quantity; daily passive close intent includes Position ID, purpose and generation.
- Current gross not released before NT fill; close capacity preserves submitting/unknown/cancel-pending commitments.
- Final admission includes independent close-side net scenarios and opening potential gross.
- Existing RuntimeUniverse socket stop; no kill/REST cleanup as substitute for native managed exit.

## Acceptance

A run needs actual maker fills, NT Position changes, SIM attribution with a valid 1s markout sample, daily same-leg passive close and observed gross reduction, bounded portfolio/symbol exposure, final dispatch rejection/replan evidence, net single-close-side protection, reduce-only stop recovery and clean shutdown with no orders, positions or inflight state. Sending a close is not convergence. Untouched branches are UNVERIFIED, not PASS.

The receipt and all rotated event segments are retained. Queue drain/write failure, deadline without required coverage and retry exhaustion remain FAIL/PARTIAL. No historical receipt is upgraded to the new source.

## Evidence boundary

Local tests and BacktestEngine fixtures are construction evidence only. A successful Sandbox run proves only its supplied set, duration and budget; it does not prove 30-symbol continuous allocation or Production risk readiness.

AdaptiveSpread 4bps floor and 3/1/1 controls are initial, uncalibrated policy. Sandbox Instrument fee fields are explicitly simulated; Production requires authenticated account-fee provenance and rejects fallback. Daily-loss and inventory scale are independent; vol observation lookback is independent of GLFT horizon. General parameter hot update is not implemented in this construction.

Authoritative loaded build identities and evidence paths: LATTICE_BUILD_BASELINE.md. Historical plans and evidence remain history, not active authorization.
