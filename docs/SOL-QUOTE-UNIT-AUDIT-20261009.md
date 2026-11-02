# SOL Quote Unit Contract Audit

Date: 2026-10-09
Scope: canonical `app/lattice_live.py --run-order-lifecycle` quote gate

## Finding

The pinned MMRS owner is `market_maker_rs::strategy::glft::GLFTStrategy::calculate_optimal_quotes` at submodule revision `36899f3e910997400bc95c3a8f3606776c002fbe`.

`GLFTStrategy::calculate_optimal_spread` returns `delta` as an absolute price distance. Its source formula is:

`gamma * sigma^2 * tau + (2 / gamma) * ln(1 + gamma / k)`

`calculate_optimal_quotes` subtracts/adds `delta / 2` directly from the reservation price. There is no bps, percentage, tick, or mid-price normalization in this owner.

The MMRS volatility owner is `market_maker_rs::market_state::volatility::VolatilityEstimator`. It computes standard deviation of log returns and returns an annualized dimensionless volatility. The canonical consumer explicitly uses `sqrt(365*24*3600)` for one-second samples. This is not an absolute price volatility and does not convert GLFT's absolute price distance into bps.

The canonical consumer's outer check in `crates/lattice-adapter/src/live_quote.rs` converts each absolute side distance to bps using the observed midpoint:

`distance_bps = distance / mid * 10_000`

It then rejects either side above the configured `max_bps`. This is the correct comparison only if the MMRS absolute price unit is intentionally consumed as quote-currency-per-base-unit, which is what the owner API and implementation expose. It is not a parameter error and is not warmup behavior.

With the configured gamma `0.5` and kappa `1.5`, the adverse-selection term is approximately `1.150728...` quote-currency price units before the inventory term. Therefore the 50 bps per-side limit requires a midpoint above approximately `115.07`. ETH can pass at its current price; SOL cannot. No pinned source/API or project contract was found that authorizes multiplying GLFT output by midpoint, converting gamma/kappa, or interpreting the output as normalized bps.

## Decision

Do not change `max_spread_bps`, gamma, kappa, volatility sampling, or the MMRS owner. A mid-price scaling patch would change the model's unit semantics without an owner/API contract and would be an undocumented parameter workaround. The correct current behavior is fail-closed rejection, with diagnostics sufficient to calibrate or obtain an explicit upstream normalized-price contract in a separate task.

## Added Observability

The loaded Lattice artifact now exposes and the canonical lifecycle receipt records:

- observed midpoint;
- raw model bid/ask;
- each absolute side distance and each side's bps;
- annualized log-return volatility;
- contiguous and completed one-second buckets;
- missing seconds and cohort resets;
- equal and regressed timestamp counters;
- plan attempts and exact block reason;
- explicit `model_price_unit` and `volatility_unit` labels.

These fields do not alter order conditions. The pre-existing Testnet E2E evidence at `evidence/Order-Enabled-Testnet-E2E-20261009.json` is unchanged.

## Validation Boundary

Local loaded-artifact fixture: SOL-scale midpoint `80.02`, raw side distance `0.5754274235`, `71.9104503` bps per side, rejection `QUOTE_SPREAD_EXCEEDS_MAX`, exit `0` for the diagnostic probe and zero orders.

The requested fresh real SOL entry was not retried after the unit audit because the contract remains fail-closed and no authorized semantic repair exists. The Testnet SOL entry acceptance criterion is therefore BLOCKED by this unit-contract issue, not claimed as passed. No new order was submitted.
