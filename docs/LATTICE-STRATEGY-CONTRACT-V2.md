# Lattice strategy contract V2 — architecture freeze

Authority: latest user instruction delegates strategy algorithm, inventory/entry/exit and protection-day decisions to Hermes. Supersedes unapproved numeric configuration proposal as an activation prerequisite. This contract is implementation specification, NOT evidence of existing caller/loaded/runtime capability. Existing V1 remains unchanged until atomic caller migration.

## Owners and configuration

NT owns account/orders/positions/reconciliation; existing admission, reservation, router and managed stop remain sole owners. Existing native market-state/target decision owner will be extended, not duplicated. MakerInventory remains executable sizing owner; MakerEconomics remains cost/attribution owner, native close admission remains close owner. Python only transports exact fields/events and orchestrates NT.

Only user-facing trading hard caps are maximum total notional and single-side exposure. Preserve existing safety/quote configuration while its callers remain; do not delete old fields until callers atomically migrated and verified. No direction/target fractions, fixed entry/exit timing, expected fills, strategy switches or runtime controls added to config. Fixed numerical precision, three ladder slots and algorithm version are software contracts, not monetary risk caps. No180/360 policy, no leverage multiplication of equity risk budget.

## Direction and units

Use completed native bars only; direction inputs are causal multiscale returns, sign persistence, volatility-normalized deviation from causal reference and pullback shape. Select effective scales from observed return-decay/variance stability over retained history rather than user-specified MA/RSI windows. Insufficient stable history means Uncertain, never guessed Range. The implementation must publish selected horizons/sample support/version in every decision.

Each score is a dimensionless bounded rank against its own strictly prior causal distribution; current active bar excluded. Combine the four evidence families by their concordance; contradictory evidence reduces conviction rather than averaging into a direction. State categories Range/Up/Down/Uncertain/Abnormal. Enter or reverse only when new-direction evidence exceeds prior accepted entry evidence and persists across causal completed observations; maintain existing direction with weaker evidence. If evidence is unavailable stale/invalid → no risk increase. No claim of calibrated probability or known future.

MMRS historical sigma is stddev(log returns), not simple-return sigma and not annualized unless explicitly labeled. V2 direction uses log returns consistently for normalization, with exact log-ratio checked native conversion; older simple-return DirectionBaseline remains V1 and must not consume log sigma. No silently substituting scale. Model wire carries return_kind, interval_ns, sample support, source clocks and algorithm_version.

## Target and three-level budget

Total notional budget is bounded by existing native admissible margin/risk headroom and declared max-notional/side caps. Dynamic stake monotonically decreases with uncertainty, adverse flow, costs, poor quality and risk; losses alone never increase it. Target and band derive from direction conviction and causal executable exit room, not config direction percentages. Unknown source coverage gives zero risk-increase permission.

Budget allocation sequence: total budget→dynamic stake→side budget→three level budgets→actual inventory+pending bounds→venue step/minimum→final portfolio admission. One shared reservation budget, no replenishment on each price grid crossing. Three levels derive distinct executable marginal utility after costs/liquidity; normalize weights within SAME remaining side budget; omit rather than inflate below-minimum levels. Real pending remains counted until authoritative terminal reconciliation.

Up hypothesis: bounded positive target; allow additions only in finite causal pullback zone supported by intact trend/persistence/recovery shape and positive prospective exit room after all verified costs. Price leaving/invalidation of that zone never increases demand. Down symmetric. Range target near neutral around causal reference; Uncertain contracts target and forbids old-direction additions; Abnormal forbids risk increase and routes risk-reducing actions through existing owners.

## Exit and transition

Target-preserved directional inventory and oscillating surplus are budget distinctions within same NT inventory, never separate position books. Normal reductions only actual reducible quantity minus existing close reservations and only prospective net gate eligible; do not force entire trend position flat on profit. Strategy invalidation/causal holding-horizon expiry/risk action can exit at loss; no profit gate on forced reduction. Holding horizon follows current hypothesis evidence decay, not fixed config timer.

Reversal: cancel old increases while still counting pending→shrink target→reduce old leg→verify native order/position terminal facts→permit new opposite leg. Hedge opposite entry never satisfies old-leg closure. Passive invalidation exit precedes taker escalation; taker only established approved hard-risk/emergency/stop reduce-only conditions, never opening or fill-forcing. If existing emergency policy cannot authorize escalation, remain blocked and report limitation, do not invent threshold.

## Microstructure V2

Native NT OrderBook multiple levels plus ordered book delta/batch events and trades feed depth-weighted imbalance and event-flow imbalance. Aggregate L2 deltas do not reveal every individual order intent: label size changes/trade-correlated depletion vs unattributed depletion; never assert cancellation from every negative depth delta. Sequence gaps/resync/crossed book invalidate permission. VPIN only adjusts risk tolerance/aggressiveness, never standalone direction. L2 changes execution permission/price/quantity, not inventory ownership or account risk limits.

## Accounting/protection

UTC natural day. Flow-adjusted equity loss removes only verified deposits/withdrawals/transfers with authoritative complete coverage and exact replay IDs. Funding/fees/trading PnL are not external cashflows. Day rollover does not auto-clear manual/hard-risk latch or suppress unresolved prior-period obligations. Missing cashflow coverage forbids new risk, not fake zero. Closed trade input dedup uses authoritative position/trade identity and final native economics, never independent Python PnL calculation.

Entry fees and funding allocated by exact position event/lot provenance, quantities and funding accrual interval. In Hedge shared-symbol funding without leg provenance stays unavailable. Partial reductions consume allocated cost in SAME economics owner; no separate position ledger. Unknown costs forbid profitability claims/normal-profit exit approval but cannot prevent native terminal reconciliation or authorized risk reduction.

## Acceptance order and release boundary

M0→M1a→M1b→M1c→M1d→M2→M3→M4→M5→M6→M7→M8. Do not implement downstream while predecessor unclosed. M0 native rebuild records source/config redacted digest, toolchain/lockfile/profile/artifact equality. Source archive is not reproducibility. Every trading capability needs owner/source→wire→caller→loaded→venue runtime; accepted/canceled without fill never proves position lifecycle. Algorithm freeze does not claim calibration, profitability, direction caller activation or M0 PASS by itself.
