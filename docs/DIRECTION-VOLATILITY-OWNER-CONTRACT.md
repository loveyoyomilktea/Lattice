# Direction volatility producer — exact owner contract finding

Inspected MMRS market_state/volatility.rs calculate_simple, not implemented a competing estimator.

Existing VolatilityEstimator::with_annualization_factor(Decimal::ONE).calculate_simple(prices) returns UNannualized SAMPLE standard deviation of LOG returns. Target baseline currently consumes SIMPLE returns and explicitly positive per-bar simple-return volatility. These are different contracts; cannot silently feed log volatility or existing annualized QuoteEngine sigma as if identical.

Also calculate_simple accepts2 prices but divides variance by returns.len()-1;2-price input yields denominator0. A minimum3-price caller guard is mandatory if reusing it. Existing arithmetic uses unchecked Decimal division/multiplication; extreme inputs need explicit checked owner adaptation or error handling, not Python formulas.

No live bar/volatility producer promoted. Proposal shadow baseline is not approved merely by Production execution permission. Contract decision: either explicit reviewed log-return normalization version (native simple direction numerator remains separately labeled), or approved native simple-return estimator seam on same MMRS owner. No new formula/state owner in Python.
