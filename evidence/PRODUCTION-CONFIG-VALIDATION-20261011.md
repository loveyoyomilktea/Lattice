# Production Channel Configuration and Validation

Status: CONFIGURED_LOCALLY / PUBLIC_METADATA_PASS / PRIVATE_AUTH_NOT_VALIDATED / ORDER_GATE_CLOSED

## Production config

`config/production.json` is a local ignored file. It now specifies:

- `environment=PRODUCTION`, endpoint `https://fapi.binance.com`
- Credentials reference `${BINANCE_PROD_API_KEY}` and `${BINANCE_PROD_API_SECRET}`
- `trading_enabled=false`
- Explicit ten-symbol USD-M perpetual universe and exact per-symbol quantity map
- No `max_runtime_secs`, cycles, or hold-after-flatten control is present. The starting production file had no runtime duration to preserve. A minimal runtime object contains only `network_enabled=true` and `expected_position_mode=HEDGE`.
- Portfolio limits: total delta 1.5, per-symbol 0.15, gross 2.0, net 1.0; RiskParity, correlation threshold 0.8, HedgeCalculator disabled. These are operator-selected, not empirically calibrated.
- Quote gamma/kappa and provenance copied without alteration: all ten per-symbol kappas are equal, with `fill_count=0` and source `TARGET_SPREAD_INITIAL_UNCALIBRATED`. This is an intentional shared initial target, not symbol-specific fit evidence.

## Signal initialization

Values are explicit uncalibrated initial settings: OFI window 5000 ms; VPIN bucket volume 5 base units; 20 buckets; toxicity threshold 0.7; midpoint coefficient/skew cap 1/1 bps; VPIN coefficient/cap 2/2 bps.

MMRS VPIN consumes trade size in base units, completes a bucket at its volume threshold, and becomes ready after the configured number of completed buckets; readiness then uses a rolling bucket window. A volume of 5 increases the bucket threshold relative to the prior value 1, but one common base-unit value spans assets with very different prices and trade sizes. This is not calibrated timing or toxicity equivalence across symbols. The live signal code bounds widening as `min(VPIN * vpin_bps_per_unit, max_vpin_widening_bps)`; the chosen coefficients permit up to 2 bps per side before tick rounding. This may affect quotes, but no Production caller/runtime effect has been verified.

## Public venue metadata

One public GET to Binance USD-M `/fapi/v1/exchangeInfo` succeeded. All ten configured symbols were `TRADING` `PERPETUAL`. Their configured quantities were within `LOT_SIZE` min/max and aligned to `stepSize` at the time of inspection. Reported minimum notionals were ETH/LINK/LTC/BCH 20 USDT and SOL/BNB/XRP/ADA/AVAX/DOT 5 USDT.

A public ticker snapshot was compared with configured quantities. All ten calculated notionals exceeded the reported minimum at that snapshot. Several are close to the floor; this is not a durable guarantee as prices move. No quantity was raised automatically. No order was submitted. Venue metadata and price are public observations, not signed account authorization or execution evidence.

## Environment and secret handling

The three local `.env` keys were renamed in place, preserving values: `BINANCE_TESTNET_API_KEY` -> `BINANCE_PROD_API_KEY`, `BINANCE_TESTNET_API_SECRET` -> `BINANCE_PROD_API_SECRET`, and `REDIS_PASSWORD` -> `LATTICE_REDIS_PASSWORD`. File mode remains 0600. No secret values are recorded here. `git check-ignore` confirms `.env` and `config/production.json` are ignored.

The config loader resolved both production credential references to nonempty values. This proves variable resolution only; it does not prove that the values belong to the production account or have the intended permissions.

## Blocking boundary

Current `app/lattice_live.py` routes data-only runtime and signed metadata/preflight callers through `BinanceEnvironment.TESTNET`; `run_data_only` explicitly rejects non-TESTNET config. The order lifecycle also rejects Production and is TESTNET-only. There is no canonical Production read-only caller available for a signed account readback. No direct REST signing request was attempted because it would bypass the canonical NT boundary.

Accordingly, production key validity, read and Futures trade permissions, withdrawal-disabled state, and IP allowlist were not verified. These must be checked in Binance API Management. Public exchangeInfo does not expose them. `trading_enabled` remains false and no production order/readback was issued.

## Verification

- `load_config(config/production.json)`: PASS; endpoint/environment match; secret references resolve; `trading_enabled=false`; no runtime duration; 10 symbols; 10 quote overrides; all quote provenance fill counts are zero.
- `tests/test_config_environment.py`: 11 passed.
- Public exchangeInfo/ticker retrieval: PASS; current symbols, lot steps, minimum notional, and snapshot notional compared.
- `.env` and config ignore rules and `.env` mode 0600: PASS.
- Canonical signed Production validation: BLOCKED / NOT RUN (no Production caller).
- Order lifecycle: NOT RUN; production trading remains disabled.
