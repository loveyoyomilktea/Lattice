# Quote spread calibration contract

This change provides pure validation, selection and analytical feasibility helpers in `app/quote_calibration.py`. It supplies no calibrated values, performs no fitting, and grants no execution permission. Schema, parser and `quote_contract` integration remain a separate parent task. Existing defaults must not acquire a `CALIBRATED` label simply because their numeric fields validate.

## Per-symbol overrides

Call `validate_quote_overrides(overrides, symbols)` with the complete nonempty configured symbol list. Override keys must match that scope exactly: no missing symbols, extras, duplicates, whitespace repair, case conversion, wildcard or global fallback. Each entry has exactly:

- `gamma`: positive finite int, float, decimal string or Decimal; booleans rejected.
- `kappa`: same numeric contract.
- `provenance`: the exact fields below.

Provenance fields:

| Field | Requirement |
| --- | --- |
| `symbol` | Exact matching override key |
| `contract_version` | `RELATIVE_MID_V1` |
| `source` | `CALIBRATED` |
| `evidence_ref` | Nonempty string identifying independently reviewable evidence |
| `method` | Nonempty string describing parameter estimation and gamma selection |
| `order_exposure_seconds` | Positive finite decimal, excluding booleans |
| `fill_count` | Nonnegative integer, excluding booleans |

Validation returns detached dictionaries and preserves numeric tokens. It checks declarations, not evidence authenticity or statistical sufficiency. The caller must review the referenced evidence, its observation window, symbol/venue, distance bins, side, exposed order durations, fills, estimator, units, uncertainty and gamma selection criteria before promotion. Metadata alone cannot prove calibration. No production override example is provided because no fit has been established.

`select_quote_override(overrides, symbols, symbol)` revalidates the entire scope and returns `risk_aversion`, `order_intensity`, and `provenance` for the requested symbol. These names map gamma and kappa to existing native constructor fields. Keep provenance in diagnostics/config metadata; do not pass it as a native constructor argument. Selection has no fallback and does not mutate the caller's input. Parent integration must preserve all other quote parameters and spread gates, verify the full existing unit-contract mapping, and decide explicitly when an override is required. Helpers do not alter `quote_contract` or its accepted schema.

## RELATIVE_MID_V1 analytical feasibility

The explicit version is mandatory for `glft_spread_feasibility(gamma, kappa, max_spread_bps, contract_version=...)`. It assumes the full existing RELATIVE_MID_V1 contract: relative-to-mid model price; inverse-relative-price gamma and kappa; annualized log-return volatility; years; base-unit inventory; observed midpoint scaling; per-symbol order base quantity scaling. It does not infer or convert legacy absolute-price parameters.

The pinned GLFT spread formula has fixed full-spread contribution

`(2 / gamma) * ln(1 + gamma / kappa)`.

In relative coordinates at the observed midpoint, its fixed one-sided contribution is

`fixed_half_spread_bps = 10000 / gamma * ln(1 + gamma / kappa)`.

The volatility contribution to full spread is nonnegative. Inventory and penalty move the reservation price and redistribute the two distances, so they cannot make both sides fit a cap below this fixed half-spread. The helper returns a Decimal fixed contribution and `necessary_condition_met`; it compares the fixed contribution with the one-sided maximum. Passing is only a necessary condition. Actual volatility, inventory, terminal penalty, minimum spread, rounding, signal adjustments and market constraints still require the native quote owner's checks. Feasibility does not establish calibration or executable quote readiness.

For gamma `0.5`, kappa `1.5`, the relative fixed half-spread is approximately **5753.641449 bps**. Both sides cannot fit a **50 bps** maximum even at zero volatility and zero inventory. Midpoint scaling cannot rescue these values under this relative contract. The corresponding legacy absolute-price expression has different units; values cannot silently migrate between contracts. No alternative parameter pair is proposed to force the gate open.

## Why zero order exposure cannot fit kappa

For `lambda(d) = A * exp(-kappa * d)`, distance-conditioned fill counts need observable exposed order time at those distances. Public ticks or a rejected quote plan provide no exposed maker-order lifetime. With zero order exposure, zero fills carry no information about the order-fill intensity slope: kappa is unidentifiable. The validator rejects zero exposure even when provenance says `CALIBRATED`.

Zero fills with positive exposure are a different observation and are represented without fabricating fills. Acceptance of that metadata does not establish that a finite kappa fit is identifiable or adequate; the evidence reviewer must assess distance coverage and the estimator. Gamma is a risk preference selected against risk/utility criteria, not a fill-decay slope inferred from public ticks. A lack of orders is not permission to guess gamma or kappa.

## Verification

Tests contain explicitly synthetic metadata and analytical fixtures only; none are production calibration evidence.

Run with the approved environment:

```
.venv-nt-wheel/bin/python -m pytest tests/test_quote_calibration.py -q
```

Development exercised RED then GREEN for the analytical term, scoped metadata validation, and quote override selection/invalid scopes. No network, vendor edits, builds, or commits are required.
