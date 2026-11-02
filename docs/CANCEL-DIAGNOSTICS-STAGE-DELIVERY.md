# Sandbox lifecycle borrowed-prior stage delivery

Status: PASS_SANDBOX_LIFECYCLE_BORROWED_PRIOR_UNCALIBRATED_STAGE_ONLY.
Original unchanged full classifier returned PASS_SANDBOX_ORDER_LIFECYCLE / exit 0 for 600s CLUSDT,SAMSUNGUSDT,XAUUSDT,342 submitted. Exact receipt: runtime/evidence/cancel-diag-xau-receipt.json. No symbol replacement or quote-policy adjustment was required. XAU maker entry 0.028 at4030.14, stop reduce-only Market exit0.028 at4031.50; not passive close proof.

Per-order source cancellation diagnostics are in cancel-diag-xau-final-analysis.json:105 canceled IDs;64 desired withdrawal,41 price/quantity/intent change. Original withdrawal reasons:24 quote event freshness,18 native quote/instrument unavailable,21 account/reservation risk changed,1UNKNOWN.65 canceled orders had monotone QuoteTick observations; none had opposite BBO reach.40 had no admissible observation; do not interpret as no touch. Median accepted-to-canceled lifetime3.967786513s. A real maker fill occurred without changing levels/fees/gamma/kappa or matching probabilities. Prior historical zero-fill causal dominance remains unproven.

Original full sink:accepted1060667=written672714+coalesced387953;pending/rejections/writefailed0;clean managed stop,local readback clean. Every symbol COMPLETE under unchanged current gate. No signed Binance remote proof is claimed.

One separately scoped90s canonical restart pressure attempt used310MiB (default512MiB unchanged/restored after experiment). It recognized and evicted2 real quote-only archives/33552617bytes, retained all preexisting protected row prefixes including rotated active archive. It later exhausted protected budget:write_failed1,critical_rejected13,diagnostic_rejected8,pending23;FAIL_CLOSED/exit1,managed stop clean. Thus real eviction/restart and failure latch exercised, NOT sustained-capacity PASS, NOT zero-loss of all newly accepted queue rows. Original successful lifecycle remains a separate earlier cohort. Verification:cancel-diag-eviction-verification.json.

N08 completed340 of4096;first eviction needs3757 more completion events (~110.5 additional minutes at340/600s), longer than20min prior.No automatic renewal or long run launched.N10 retired identities0,generations0,epoch floor0,symbol generation floors3;no remove/readd or checkpoint restore runtime proof.N11 native5s peak CL33,Samsung33,XAU176;capacity65536.Not naturally exercised,not logically impossible.No artificial live trades.

Kappa source remains ApprovedPriorUncalibrated,kappa10000;gamma accepted0,all1517 attempts rejected INSUFFICIENT_SIM_TRADES. Explicit run approval1793027326752827121 to1793028526752827121(20min),unchanged expiry on pressure restart.Strategy does not renew;borrowed marker rejected outside Sandbox.Original config bytes restored.No Production launch or authority.

Local gates:1896 Python pass/437 subtests;495 native workspace tests(excluding PyO3),clippy0;one Lattice release build installed alias f72f59f587c466e88ab3533a4af38bda025a3e6ae189175ecfcb7f9b2026807b.NT wheel unchanged.Worktree remains dirty,no false clean commit.Full4-stage calibration/capacity acceptance incomplete.
