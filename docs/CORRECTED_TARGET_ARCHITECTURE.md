# Corrected architecture authority (supersedes earlier Target draft)

Current user instruction: 完整架构与施工方案（修正终版）.

Single production owners:
- NT: market/account/order/position/time/lifecycle/persistence truth.
- MMRS: raw features normalization, GLFT center consuming q_eff, AdaptiveSpread + toxicity and fee-floor final halves, utilization scaling and portfolio risk.
- LATTICE: target projection q*=C/mark*clip(.5Z_OBI+.5Z_OFI,±.3), q_eff; conditional weak-side boost; action intents; no standalone FairValue or full HS.
- SIM: sole markout3s/10s and bounded rolling toxicity observations; no strategy parameter/order mutation.

Corrected quantity: strong=B, weak boost only if significant raw Z predicts inventory reduction; q_eff signs mirrored. q_current .65*C/mark hard boundary disables accumulating side; native execution owns reduce-only. Intensity kappa and size boost coefficient use distinct identifiers.

Withdrawn: unconnected LATTICE FairValue primitive and its test were deleted before any extension build/caller integration. Previous draft decision claiming LATTICE FairValue authority and SIM-parameter calibration semantics is superseded by this document.

Decisions: Z10s; beta .5/.5; target initially no additional smoothing (bounded target already, no unapproved extra lag); size boost1.0; qhard .65 capacity; min_ratio .1 only for separately authorized extreme protection, never strong-side ordinary skew. SIM signal proposed min30 resolved marks, adverse mean below -2.5bps, TTL10s, recovery on fresh nonnegative resolved population (SIM owns these calculations). VPIN quantiles must be measured per instrument, no made-up calibration.

No new wheel build until independent native inputs converge. Runtime validation remains unpassed for20 symbols. Existing residual pathB evidence preserved; no repeated deletion.
