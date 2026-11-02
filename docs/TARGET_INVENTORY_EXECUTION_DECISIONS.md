# Current authorized execution and owner decisions

Authority: TARGET_INVENTORY_AUTHORIZED_SPEC.md, received via user clarification paste, SHA256 ad633486a8ce7937c245a4568c03312816c0e8772b27168c3e3647f4d05b6711. This supersedes the earlier no-Target/no-SIM-feedback policy for this task. Raw Z-scores retained; target projection alone clips ±0.3. SIM supplies observations only; any adaptive parameter calculation belongs exclusively to MMRS calibration owner, gated by sample quality and TTL. No direct SIM-to-quote mutation.

Source discovery:
- Original NT Cache exports mark_price, index_price, funding_rate; no alternate market data owner is needed.
- MMRS calibration.rs supplies RiskAversionCalibrator::calibrate_from_history (inventory and period PnL) and OrderIntensityCalibrator; it does not currently establish a markout feedback API. Must not relabel markout as PnL or fabricate calibration evidence.
- Original Redis add_instrument serializes currency codes but does not persist associated currency definitions. Fresh native read found PTBUSDT instrument with base PTB and no currencies:PTB record. Evidence: runtime/evidence/rebuild/ptb-native-readonly.json. No Redis mutation performed in this task.

Implementation decisions eligible without further formula changes:
- Z-score rolling observation window: 10 seconds, inside 5–20s requested; independent per instrument, no gap interpolation.
- alpha1=alpha2=0.0001 quote-currency units as the written additive FairValue formula; not silently interpreted as relative bps.
- Size amplification initial coefficient: 1.0 (distinct name from MMRS intensity kappa).
- Hard inventory threshold: 0.65 × capital_allocation / MarkPrice, inside requested 60–70%; signed account position remains sole source.
- VPIN thresholds: per-instrument rolling empirical quantiles, no synthetic warmup data; minimum usable sample count and temporal sampling must be tested before activation. Not yet calibrated or written as claimed fitted values.
- Funding bias capped at 1.5bps; original signed NT funding observation required.
- Build: do not build while independent source repairs remain in flight. Freeze source/hash; one NT wheel and one Lattice release as required; compiler failures require explicit refreeze and count increment. No repeated launch after interrupted monitoring.
- Disk: preserve canonical source/target/release, Cargo registry/git and SIM; only audited disposable noncanonical caches/log copies may be removed, with receipts. No cleanup performed yet.

Unresolved instruction conflict: quantity §3.2 says strong=B but also decreases bid via B*max(min_ratio,1-k*abs(q_eff)/q_max). Repeated weak-side-only statements conflict with the explicit double-sided formula; no silent choice or claimed acceptance.

Status: construction in progress; no runtime module promotion from source probes or isolated tests. Production DEFERRED.
