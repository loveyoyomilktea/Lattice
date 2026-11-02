# Authorized uncalibrated Testnet activation

User accepted the first options after the clarification timed out: conservative portfolio-risk initial values and explicitly uncalibrated signal initial values. Task19 stays stopped. Only portfolio_risk and signals were added to the canonical private Testnet config; parsed remaining fields, including credentials and GLFT parameters, were compared unchanged. Private config is not committed.

Portfolio values: max_total_delta_multiplier=0.1, per_symbol_max_position_multiplier=0.1, max_gross_exposure_multiplier=0.2, max_net_exposure_multiplier=0.1, allocation_strategy=RiskParity, correlation_threshold=0.8, hedge_calculator_enabled=true (suggestions only). Limits reference the previously approved equity contract. These are experiment controls, not calibrated economic settings.

Signal values: ofi_window_ms=5000, vpin_bucket_volume=1 base unit, vpin_num_buckets=20, vpin_toxicity_threshold=0.7, midpoint_bps_per_signal=1, max_midpoint_skew_bps=1, vpin_bps_per_unit=1, max_vpin_widening_bps=1. Fixed base-unit VPIN buckets are not economically comparable across symbols and require later calibration. No GLFT gamma/kappa, spread bound, unit contract or quantity baseline was changed to force entry.

One canonical ten-symbol 180-second observation follows fresh signed preflight. Report actual native_signal_quote_impact, portfolio_admission and blocked events separately. Missing upstream volatility, signal warmup or other scope blockers do not prove portfolio enforcement or all signals exercised. Keep raw receipt/process status and terminal readback; no retry to force fills.

Raw artifacts: runtime/risk-signal-activation/. Final evidence: evidence/Testnet-Risk-Signal-Activation.json. Results and active capability claims must be read from that receipt, not this initial-value declaration.
