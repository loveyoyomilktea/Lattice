# Correlation inputs and hard admission contract

Sparse native quote returns now carry both interval endpoints. Only completed buckets are used; the active bucket is excluded. Canonical caller intersects exact (start,end) intervals rather than ending timestamps alone. No interpolation, carry-forward or synthesized return is introduced.

All configured positions and pending orders remain in portfolio scope. Positive prices and positive observed volatility remain mandatory for RiskParity. Zero sigma is still fail-closed; no epsilon or silent universe removal.

Correlation absence is separated from hard exposure admission. Constant or fewer-than-two common returns produce correlation_status=UNAVAILABLE_CONSTANT_OR_INSUFFICIENT, timestamp=None, no observed pairs and no hedge suggestions. Variance reports the conservative Cauchy bound (sum(gross_reserved_notional_i*sigma_i))^2, not an identity-matrix independence assumption. Gross/net/delta/symbol allocation constraints are unchanged and still enforced through Rust admit_candidate. Valid varying, equal-length aligned returns continue to use MMRS CorrelationMatrix/PortfolioRiskCalculator.

This implementation does not make unavailable correlation measured, does not enable hedge orders, and does not prove realized profits. Scope: Lattice own native adapter, PyO3 binding and existing canonical caller; no vendor/config/credentials changes. Local test results and Testnet result are separate; see evidence/Correlation-Input-Testnet.json for venue observations.
