# S1 current account-fact boundary

Status: SOURCE_AUDITED_NOT_DELIVERED. No venue requests. Native parser RED test compilation is in progress under original NT target; this is not a B1 wheel or installed new artifact.

Raw ACCOUNT_UPDATE currently exposes wallet/cross-wallet balances, balance-change and position rows, while ORDER_TRADE_UPDATE exposes cumulative quantities and selected realized-PnL/commission fields. The existing parser drops explicit zero-wallet rows and discards partial-account provenance. One inline RED test has been staged; production parser implementation has not been changed before actual RED execution.

These raw fields do not directly report full account available/initial/maintenance margin. The continuous cut implementation must not advance baseline generation merely because an event arrived. The architecture-internal paths under evaluation are: (1) preserve exact partial raw facts and mark unsupported margin coverage NOT_READY; (2) project a conservative financing envelope in the existing native financing/risk owner from immutable signed baseline, cumulative acknowledged reservations/fills and current venue tiers, with explicit loss/fee/funding/price bounds; (3) asynchronous bounded signed recalibration through the same execution owner. No new margin ledger or synchronous admission REST is permitted. The conservative-envelope path needs proven formulas/coverage; it has not been claimed possible or complete here.

The lack of direct WS available-margin fields is not yet treated as an architecture-escalation decision: native-owner projection and read-only recalibration must first be investigated and tested. Unsupported events remain fail-closed. Historical remote UNKNOWN and M1a receipt are unchanged.
