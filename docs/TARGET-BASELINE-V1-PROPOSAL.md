# Target strategy baseline V1 — proposal, NOT approved/effective configuration

Authority: target delivery plan section14 requires numeric policy confirmation before automatic caller activation. This document proposes explicit values to end that dependency, not calibrated alpha or a live rollout. No config/runtime values are changed by this file.

## Proposed shadow baseline

Completed NT 1-minute bars only; close-to-close simple return, not future data. One per-symbol existing native direction owner. Native completed-bar return and volatility producer still needs wiring; do not substitute Python arithmetic or annualized quote sigma.

- windows in completed bars:5/20/60; weights:1/2/1.
- normalization: explicit per-bar simple-return volatility computed using trailing completed data only; require full60-bar coverage, no gap. Exact estimator contract needs native producer verification before caller implementation.
- native bounded score s=z/(1+abs(z)); not probability/confidence calibration.
- entry threshold:0.35; hold threshold:0.15.
- entry confirmation:3 completed bars; exit confirmation:2.
- cooldown:5 bars; emergency risk actions exempt.
- bar duration:60000000000ns; validity:120000000000ns.
- max_abs_return:0.20 as invalid-input boundary, NOT risk-stop or loss budget.
- shadow only; missing/stale/invalid/warmup => Unknown and no new opening risk.

## Proposed target execution baseline (requires risk/units review before approval)

- directional target uses at most0.25 of EXISTING per-symbol admitted risk-notional capacity, never leverage-amplified equity risk.
- inventory band half-width at most0.05 of same capacity; clip to original hard bounds and all-account shared budget.
- Range neutral target with same bounded band; Unknown never Range.
- existing approved venue minimum/steps and ladder weights retained, omit below-minimum levels, no quantity increase to chase a minimum.
- no new absolute account-currency amounts and no180/360 experiment policy.
- direction reversal remains existing native transition: stop old opening, retain pending until terminal, reduce old leg first.
- entry pullback/time-stop/profit threshold, actual fees/funding allocation and ordinary exit estimates remain REQUIRED_NOT_SELECTED. Cannot activate complete strategy from this partial numeric proposal.

## Decisions still needed

1. Approve/amend shadow direction baseline separately from target risk fraction/band; neither is calibrated or order authorization.
2. Agree explicit entry pullback, maximum-hold/time-stop, normal-exit net threshold and timeout policies; no silent defaults.
3. Existing user-approved risk policy remains authoritative and is never relaxed by these numbers.

Production order authorization remains separate after local safety/execution closure. Engineering delivery cannot be claimed complete while these decisions/native producers are absent.
