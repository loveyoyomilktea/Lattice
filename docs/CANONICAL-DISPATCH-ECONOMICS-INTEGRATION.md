# Canonical dispatch and economics integration — intermediate evidence

Status: PARTIAL. No Production access/orders.

## Verified promotion (supersedes intermediate entries below)

Correct NT compilation exit0 (84m09s). Extension-only wheel packaging omitted Python wrappers, so initial isolation fell back to old environment: recorded failures were NOT accepted. tools/package_nt_candidate.py adds same-source wrappers and rebuilds RECORD; corrected package then imported from isolated candidate path. Candidate full1272 passed/266 subtests; installed via uv into canonical .venv-nt-wheel; exact installed extension path read back; canonical full1272 passed/266 subtests (/root/lattice-installed-full.log). Cache/funding/shared-close/fence7 passed on installed wheel. Original wheel retained.

Wheel f798e0d841bec6d8fd94dcdd5f3be4c3e8b5557326004a372ff56819a515c86a.
NT extension c2a3272b02f9d94db4b8cbdaf4b9b8a0b044d824b6ed88d0b5ea39f63d4d82a1.
Lattice extension f487a3d593749d6844baa18c99dbd129b1c25c636b7451b0d94af5072ced2c4f.
Source HEAD plus dirty vendor patches, not HEAD-only provenance. See LATTICE_BUILD_BASELINE.md.

New lattice loaded: regime/economics/normal-exit/fence/canonical focused151 passed. Decimal0.50 formatting fixture corrected without numerical contract change. Same economics native tests18 passed via isolated rustc source harness.

Registered canonical Strategy+native factory Hedge prepare LONG/SHORT2 passed after full baseline: exact PositionId, original close owner pending snapshot, loaded shared native builder; no send/remote lifecycle. Combined focused9 passed. Full baseline predates these two added tests.

Earlier full-candidate7 failures were obsolete absence assertions (native API now loaded), corrected with capability-specific behavior while retaining reject/no reservation checks. Close fixture uses arbitrary EXACT-POS-001 and unregistered/wrong strategy: real result PositionIdentityMismatch, not invented factory failure. Probe presence alone still does NOT authorize an executable order; support() without actual order stays Blocked.

Remaining: financing producer provenance, funding polling, AccountState/flow/day handling, baseline bar producer/target sizing/VPIN caller, normal close cost attribution and scheduling, complete multi-symbol lifecycle, operations drills and runtime evidence. Production remains DEFERRED.

Latest canonical full regression after account scope tightening and registered close fixtures:1274 passed/266 subtests, /root/lattice-promoted-final-python.log. Native build locks released; no additional build required for this verified source.

Attempted real-Cache callback fixture could not inject an order: loaded Cache has no add_order/update_order public API. Recorded /root/lattice-real-close-callback.log; abandoned injection rather than add a mock owner or broaden native APIs. Registered close prepare LONG/SHORT remains proven; real execution-event/Cache callback lifecycle is NOT proven by those two tests and still requires native execution flow.



Source/caller changes:
- app/lattice_live.py fenced_maker_dispatch accepts exact NT Cache only; snapshots native state_generation around final admission, no await between validation and send. Missing loaded API or mutation rejects. Single and grouped final dispatch use this seam; group admission is rechecked. This fence does not prove remote completeness or recompute economic budgets.
- app/maker_transport_wire.py dispatch_group wraps original transport group; no reimplementation or retry. Local transport24 passed.
- canonical Strategy lazily creates one original MakerEconomicsLedger from explicit capacity/freshness; policy drift requires handover. Owned fills use existing ledger and native replay; foreign account rejected. Account identity comes from opening_policy, no fallback.
- funding page ingress is account-only/unattributed, preserves original income string, scope rejects, dedup in original ledger. UNPROVEN coverage and no watermark advancement. No polling wired.

Verification:
- focused canonical economics/funding4 passed, separate tests require explicit policy.
- focused legacy caller/target/transport/economics/funding61 passed before latest policy tightening; tightened economics3 passed.
- whole tests with dispatch/regime excluded:1127 passed/266 subtests,10 failures in newly written observe_fill_quote binding (not yet rebuilt). This is NOT whole-suite PASS. Full log /root/lattice-current-python.log.
- real Cache positive mutation fence tests RED on retained wheel missing state_generation. Missing-capability rejection passes. Real loaded tests must run after correct NT wheel installation. SimpleNamespace orchestration fixtures explicitly inject a schema-only seam, NOT native fence evidence.

Native changes queued for one parent build after source freeze:
- economics raw quote midpoint native method (subagent source, loaded RED).
- explicit TargetRegimeOwner binding (subagent source, registration added; no caller/bar subscription yet).
- prospective normal exit gate in SAME MakerEconomics owner, not realized attribution or dispatch permission (subagent source; new binding RED).

NT candidate mixed package build proc_bc915ba554d8 remains running at LTO. Log /root/lattice-nt-package-fixed-retry.log. Earlier incorrectly packaged candidate MUST NOT be installed. Correct candidate needs import/Cache/funding/shared-close tests and provenance/hash before canonical promotion. Disk around1.5GiB free; no cleanup performed in this slice.

Financing source audit: reported account totals and signed sequential snapshot APIs exist. No native leverage-bracket source found; full financing provenance/pending completeness not established. _opening_financing_facts deliberately stays fail-closed; available balance + asserted IM rate1 is not accepted as closure.
