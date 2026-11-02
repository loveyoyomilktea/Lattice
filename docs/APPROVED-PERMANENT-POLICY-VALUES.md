# Approved permanent policy values

Authoritative runtime values are in ignored project config/production.json; that entire file is not committed because it is the credential/config authority. This document records only nonsecret policy provenance.

risk.max_daily_loss=0.05 (equity fraction, day baseline definition/enforcement not yet wired); max_volatility=3.0 (annualized σ, 300%, V1 units); max_consecutive_losses=10; rapid_drawdown_threshold=0.03 with window_ms=600000; max_leverage=10. Existing portfolio gross/net multipliers2.0/1.0 remain. No180/360 constant.

load_config validates exact declarative fields, positive values and fraction bounds. Values in config are not proof of runtime circuit-breaker enforcement. Native risk/control wiring remains a separately tested gate. Production stays trading_enabled=false and native_caller_available=false.
