# Continuous Hedge Sandbox Implementation Plan

> **For Hermes:** Implement with scoped subagents and independent review; use available TDD/review skills. No execution is authorized by this plan alone.

**Goal:** Remove cumulative-count, deadline, persistence and monitoring blockers in the existing canonical Hedge Sandbox, then operate one continuous inventory trajectory until explicit stop or a genuine safety/resource fault.

**Architecture:** RuntimeUniverse → admission → NT LiveNode/Data/Execution → reconciliation remains the sole trading path. Rust owns parameters, execution semantics and retention safety; Python is caller/orchestration. Redis remains NT Cache persistence, and the observation stream remains evidence rather than a second ledger.

**Tech Stack:** Existing Rust workspace, vendored NT, PyO3, canonical .venv-nt-wheel, Redis and bounded_event_sink.

## Status and approval boundary

Planning only. No trading source/config edits, build, process start, credential read or retention deletion performed. This document is not a completed implementation or a new approval receipt.

Recommended explicit policies, pending user approval:
- Retain HEDGE, 20 historical symbols, 10000 USDT starting simulated equity and existing risk/allocation multipliers; utilization remains 0.5. This is full configured strategy budget, not maximum leverage or 100% cash deployment.
- Sandbox κ=10000 for one explicitly approved continuous session, bound to exact symbols/epochs and environment; no numeric far-future expiry. Scope lifetime ends on stop/revocation/process exit; restart/epoch change requires new authorization. This is a NEW expiry-kind contract, not silent extension of old 20-minute absolute-time approval. If user insists all approvals retain absolute time, use one explicit finite authorization instead; uninterrupted indefinite operation and finite expiry cannot both be guaranteed without future approval.
- γ base=0.5; automatic valid calibration override as current code; rejected/expired fit falls back to authorized cold-start value, not last stale fit.
- Keep NT Event Store explicitly disabled in this implementation: current canonical Python entrypoint does not enable it. Redis persists canonical state; observation stream archives evidence. Enabling redb is a separate requirement if user requires replay from Event Store; do not claim disabled Event Store has retention or crash replay.
- No automatic deletion of critical raw evidence. Compress and verify closed segments in same sink owner, preserve cold archives locally, stop early if storage headroom cannot sustain safe operation. External archive needed for stronger long-term storage guarantee.
- Proposed resource thresholds: warning at free space <3 GiB or <2h forecast; canonical safety stop at <2 GiB or <30min conservative forecast. Hard reserve <1 GiB is emergency, never the normal trigger. Measure stop/queue headroom and raise thresholds if needed; block launch if preflight cannot meet warning reserve. Memory warning available<1 GiB, stop on sustained available<512 MiB or confirmed OOM/backpressure; no fixed RSS-only stop.

## Inputs

Root /root/lattice-native-integration, base HEAD 85c19dea120dccc6165d8cd22324fa74c752e7f3 plus dirty worktree. Prior PASS is three-symbol 600s only. Prior pressure cohort FAIL_CLOSED remains unchanged.

Twenty symbols: SPYUSDT, QQQUSDT, IWMUSDT, AAPLUSDT, MSFTUSDT, NVDAUSDT, AMZNUSDT, GOOGLUSDT, METAUSDT, TSLAUSDT, JPMUSDT, HK0700USDT, SAMSUNGUSDT, EWJUSDT, SONYUSDT, STXXUSDT, ASMLUSDT, TSMUSDT, XAUUSDT, CLUSDT. Require fresh native metadata/status/admission for every symbol. Do not silently replace failed instruments.

Initial strategy caps at 10000 USDT equity: gross 20000, absolute net 10000, absolute dollar delta 15000; recompute from actual equity thereafter. Per-symbol multiplier 0.15 applies to native RiskParity allocation, not a flat 1500 per symbol.

## Task 1: Explicit continuous lifecycle and approval expiry kinds

Files: app/lattice_live.py (deadline at 4696–4704, sample-driven stop at 8583–8594), app/quote_calibration.py, config/schema.json, crates/lattice-adapter/src/live_signals.rs, crates/lattice-py/src/lib.rs, config/sandbox.json.

RED tests: bounded default remains; continuous is Sandbox-only and explicit; no deadline/sample-count stop; stop/drain/protection still works. Absolute-time prior stays strict. Session prior rejects wrong session/environment/instrument/epoch, revoked/ended session, restart reuse; independent timer/dispatch verifies authorization without waiting for a new quote. No auto-renewal.

Implement additive expiry-kind variant in the same parameter owner, with explicit run identity and documented process-unique session authorization binding. Do not infer authorization from a nonempty approval string. Do not add a second estimator or runner. Remove calibration insufficiency from stop reasons, not data-integrity/freshness/admission checks.

GREEN tests must prove fit→cold fallback, snapshot republish/version invalidation, no stale-plan dispatch, and no manufactured lifecycle full PASS while a continuous run is still active.

## Task 2: Sustainable SIM bridge

Files: crates/lattice-adapter/src/lib.rs (10000 cumulative caps at 614–620,694–702, full-history snapshot 734–736), crates/lattice-py/src/lib.rs, app/lattice_live.py receipt/diagnostic consumers.

RED test >10000 real fixture fills and PnL events through the existing bridge: no cumulative-count failure, memory bounded, exact cumulative counts/commission/PnL totals, bounded recent raw history explicitly labeled, oldest/newest watermarks. Do not fabricate runtime fills. Preserve SIM-owned pending markouts and trade counts.

Keep cumulative aggregates plus bounded recent event windows in the existing owner. Stream full original events to durable evidence rather than retaining all in Vec; do not reset the tracker. Revise full classifier representation so total event count is not confused with retained array length; preserve semantic equality of real fills and commissions, not a permissive bypass.

## Task 3: Complete and compress the evidence stream

Files: app/bounded_event_sink.py, app/lattice_live.py _record/order callbacks, tests/test_sink_physical_segregation.py and new focused retention/event completeness tests.

First ensure Submitted/Rejected/Denied/Expired and fill price/qty/commission/trade/event IDs and action-used decision inputs are complete. Unknown events default protected. Only duplicate no-action diagnostics may be coalesced; actual risk/state transitions and command-used snapshots remain retained.

Same writer seals → compresses losslessly → verifies stream hash/count/sequence range → fsyncs archive and directory → atomically commits manifest → releases hot duplicate. Manifest is segment metadata, not an accounting ledger. Active segments never externally rotated. Distinguish hot byte budget, local archive bytes and filesystem reserve; compression never claims bounded total disk.

Proposed hot budget 256 MiB and protected uncompressed segment size 8 MiB, subject to benchmark. Quotes/diagnostics retain bounded recent visibility. Critical compressed archives are never automatically age-deleted under this proposal. Stop in advance if archive backlog or storage reserve is unsafe.

RED/GREEN: mixed workload, restart at each archive transaction boundary, short write, ENOSPC, corruption, duplicate recovery, critical sequence/count equality, unknown outcome protection, compression throughput under 20-symbol-equivalent load. Existing failures remain immutable.

## Task 4: NT Cache/Redis end-to-end terminal retention

Files: vendor/nautilus-trader/crates/common/src/cache/mod.rs, crates/live/src/execution/manager.rs, crates/live/src/node/config.rs and Python config bridge, crates/infrastructure/src/redis/cache.rs, app/lattice_live.py.

Do not set purge_from_database=true and assume support: currently rejected by Rust runtime configuration. Do not use external TTL/LTRIM/FLUSH scripts. Keep deletion owned by NT Cache/database worker.

Proposed poll60s, minimum terminal grace3600s and account state checkpoint/retention24h. These are minimum age conditions, not permission to delete: require authoritative terminal status, no open/pending linked order/position/reference, reconciliation and persisted evidence/checkpoint acknowledgement. Pin unclear objects. Preserve enough owner watermark/tombstone semantics for late callbacks and recovery without unbounded tombstones.

Purge full terminal object + snapshots + indexes consistently; database worker bounded enqueue/backpressure and awaited completion/readback. If Redis async failure/unknown result, do not claim purge completed. Orders' replay event chains must not be truncated in place. Audit actual runtime maxmemory/AOF config via approved canonical credential access without logging secrets; project source only, never /etc credential bypass.

RED/GREEN real local Redis isolated test namespace under existing database adapter: active/pending never deleted; cutoff boundary; linked orders; complete snapshot/index cleanup; restart/replay; delayed callback; connection failure/retry idempotence; memory bounded. Read back exact Redis effects. Retention semantics that cannot preserve late-event safety remain a launch blocker.

## Task 5: Bounded control history and canonical monitoring

Files: app/lattice_live.py socket/history/attribution/membership containers, app/runtime_status.py, tools/runtime_universe_command.py; reuse existing native counters.

Use bounded recent views plus stream details, preserve operation idempotence and generation fences before eviction. No independent order/trade book. Poll scalar status every30s, host resources5s; diagnostics paginated and rate bounded.

Metrics: per-symbol entry/close fill count+quantity; close completion cohort with residual/canceled/partial categories; accepted→terminal lifetime; signed actual-target histogram; gross/net peaks and cap rejections; mature markout counts/distribution; adverse selection/spread capture; calibration counts/reasons/switches; all sink/Redis/NT Cache/host growth; N08 completed and rollover; N10 native retirement/checkpoint events; N11 native window peak/capacity quality.

No observer finally-stop; shutdown by explicit user or actual safety event. Transient sample/calibration reject records and continues. Integrity/persistence/resource faults may stop only through existing protection/control path.

## Task 6: Freeze, coordinated build, complete regression

All source/interface changes and independent review first. TDD targeted test executions may compile test artifacts and must be counted separately; do not promise zero compilation during TDD. Then freeze input hashes, coordinate one NT wheel build/install if vendor changed and one Lattice release build/install, followed by fresh import/load hashes and complete regressions. Ordinary build/test failures are repaired and honestly counted if an extra build becomes necessary; no fabricated one-build claim.

Run canonical venv Python full suite; cargo release workspace tests plus supported PyO3 tests; NT exact affected suites and integration tests; sink/Redis fault tests; formatting/clippy/diff checks. Do not cargo-clean canonical release. Build resources/CPU/RSS/free disk actively monitored. Preserve .venv-nt-wheel, runtime/nt-source-p9/target and Lattice target identities per baseline.

## Task 7: Launch once, monitor one continuous trajectory

Use app/lattice_live.py --config config/sandbox.json --run-order-lifecycle --execution-backend sandbox --sandbox-starting-balances '10000 USDT', with implemented explicit continuous session configuration. Do not pass --terminate-on-lifecycle-terminal. Do not loop runner invocations. Fresh native metadata, policy/session and retention/resource preflight mandatory.

Start detached under existing approved runtime supervision, read back PID/load paths/session/socket, independently query current owner status for all20. All20 membership readiness and event handling validated. Quoting may wait native warmup; no heartbeat fabrication.

No timer flatten, cap flatten or calibration flatten. User stop/drain, existing protection and serious integrity/resource failure use managed exit. On disk forecast risk, stop before evidence-writing space is exhausted. Do not silence a real unknown-account state to satisfy uptime.

Never replace loaded .so in a running process. Changes needing restart: canonical stop→terminal/readback/evidence finalization→new authorized session. New session is a discontinuity, not one continuous inventory trajectory.

## Delivery and final analysis

While running report RUNNING, not full-lifecycle-complete. Do not wait until user ends to provide launch handle/monitor path. Final report only after actual stop: counts/rates, passive-vs-flatten separation, inventory/caps distributions, economics, calibration switch/expiry events, sink/archive/Redis growth, N08–N11 observed vs not exercised, signed terminal/readback boundary, source/load hashes and build counts. Sandbox cannot claim Binance Production proof.

## Acceptance and remaining decisions

Approval needed for proposed session-lifetime expiry-kind, full configured budget interpretation, local archive/no-critical-deletion resource-stop policy, and Event Store explicitly disabled. A single approval of this specified policy bundle is sufficient; no repeated intermediate approval checkpoints. If Event Store must be enabled, expand native persistence/recovery scope before freezing and building, not after launch.

No guarantee of indefinite operation on finite storage or 20-symbol throughput before measured evidence. Guarantee target is bounded memory/disk safety and continuous operation until user stop or correctly detected safety/resource failure, never normal periodic flatten.
