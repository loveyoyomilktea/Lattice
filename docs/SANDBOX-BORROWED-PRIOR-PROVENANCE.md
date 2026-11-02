# Sandbox borrowed prior provenance

User authorization: current four-stage continuation explicitly permits an externally borrowed, uncalibrated prior only to collect first Sandbox maker-fill samples. This is not Production approval or a LATTICE fit.

Label: APPROVED_PRIOR_UNCALIBRATED_BORROWED
Scope: SANDBOX execution only; configured instrument IDs from config/sandbox.json; initial feature epoch only. No Production configuration change.

Borrowed coordinate example: pinned microstructure-sim b4308f262f6bf02f7a555cbb73632b72a042400b, README.md parameter tuning table (kappa typical 1.0–100.0); market-maker/src/avellaneda_stoikov.rs uses absolute price distances. Source: https://github.com/mwaleedta/microstructure-sim/blob/b4308f262f6bf02f7a555cbb73632b72a042400b/README.md

Selection made for this Sandbox experiment: absolute-coordinate K=100 per price unit at an explicitly borrowed reference price R=100 price units. This combination is our selection, not a published calibrated estimate for any configured instrument. Relative conversion: d_abs=R*d_relative; kappa_relative=K*R=10000 inverse relative price, equivalent to 1 per bp. The borrowed reference coordinate is fixed; it is not each instrument's observed price and does not imply any cross-instrument empirical fit.

Runtime prior value: decimal string 10000. Native source kind remains ApprovedPriorUncalibrated; exact borrowed label lives in approval_id. Validity: each bounded run records exact approved_at_ns/expires_at_ns in config/sandbox.json and its native parameter snapshot; expiry includes explicit startup/shutdown margin and is never silently refreshed by the strategy. Exposure FITTED_VALID supersedes prior through the existing single LiveSignalState snapshot selection. Prior expiry fails closed. Raw fit quality, fill count, distances, time blocks and confidence interval remain authoritative; no sample is fabricated.

Canonical config loader rejects this borrowed approval_id for non-SANDBOX environments or non-sandbox execution backends. No gamma/kappa profitability claim is made.
