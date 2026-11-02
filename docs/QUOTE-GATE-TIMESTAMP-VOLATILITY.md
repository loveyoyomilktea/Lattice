# Quote gate calibration: timestamp and volatility sampling

This commit implements two confirmed contracts.

`NT_QUOTE_PAYLOAD_ORDER_V1` receives bid/ask prices, bid/ask sizes, `ts_event`, and `ts_init`. Same event time with identical payload is `DUPLICATE` and does not mutate the sampling cohort. Same event time with changed payload and a later receive timestamp is `SAME_TIME_UPDATE` and is accepted into the current event-time bucket. Event-time regression remains fail-closed; receive-time regression is fail-closed. Binance update ID remains unavailable through the current QuoteTick callback and is recorded as null. The contract therefore does not claim exchange sequence proof.

`OBSERVED_DT_REALIZED_VOL_V1` is explicit in Testnet config. It retains observed midpoint buckets, does not interpolate or carry forward missing seconds, and computes realized annualized volatility from squared log returns divided by elapsed observed seconds. Zero volatility remains fail-closed. The previous contiguous contract remains available for compatibility.

Evidence basis: the five-minute receipt had 1,433 equal timestamps and zero true timestamp regressions, with 49–95 cohort resets per symbol and mostly one-to-two-second empty intervals. The old policy discarded these cohorts. MMRS `calculate_simple` remains unchanged and is still used by the legacy contiguous contract. No vendor change was made.

This does not resolve zero volatility by epsilon, does not widen the 50 bps spread bound, and does not claim order submission. Those are separate calibration gates.
