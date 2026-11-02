# Production grey capital scope

User explicitly specified: margin occupancy ceiling 180 USDT; maximum total gross notional 360 USDT (2x). Fixed venue leverage 10x does not expand these limits. These are ceilings, not a target or permission to consume all capacity.

Scope: approved staged plan 0–9, 1–3 crypto perpetuals, sole canonical NT LiveNode, three passive levels per permitted side, aggregate pending-aware admission. Production gate remains closed until prerequisite gates pass. Current config30 TradFi bootstrap is not silently replaced; authoritative Redis manifest must be reconciled before crypto activation.

Required enforcement: separate native financing margin cap180 and aggregate gross cap360 including existing positions, all pending orders and cancel-requested reservations. Do not substitute account equity180 or available balance180 into RiskParity reporting. Do not grant each symbol or each side360 independently. Unknown/missing facts block opening. Actual exchange free margin and per-symbol effective leverage must be fresh native readbacks. Normal entry post-only; stop/emergency cleanup explicit reduce-only exception.
