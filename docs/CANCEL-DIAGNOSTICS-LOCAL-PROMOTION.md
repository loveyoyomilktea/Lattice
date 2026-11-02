# Cancel diagnostics continuation — local promotion

Base HEAD: 85c19dea120dccc6165d8cd22324fa74c752e7f3 with preserved dirty source.

- Native frozen input manifest: runtime/evidence/cancel-diag-native-frozen.json; 167 hashes unchanged at promotion verification.
- One Lattice release build this continuation: runtime/evidence/cancel-diag-native-build.log, exit 0. Atomic canonical alias installed by tools/build_native_incremental.sh.
- Loaded alias target/release/lattice_py.so SHA256 f72f59f587c466e88ab3533a4af38bda025a3e6ae189175ecfcb7f9b2026807b.
- NT unchanged: installed _libnautilus SHA256 1329cb4af36f074f20354581096c8ff60c65180e99b64998e95b8a3ba27a4d12; no NT build or reinstall.
- Native workspace excluding PyO3: 495 passed, exit 0; clippy exit 0 (existing warnings retained).
- Final Python full3: 1896 passed, 437 subtests, exit 0. Earlier failed full/full2 receipts retained, not promoted.
- Focused native cancel wire and trade telemetry imported tests pass. Sink parent cohort 53 passed,20 subtests.
- Source/caller changes: native generation-time cancellation causes with immutable original context; bounded per-active-identity raw QuoteTick touch observations; same sink two physical classes with single budget; additive partial coverage classification does not change original full gate.
- Scoped disk cleanup removed only project target/debug after process reference check; source, release and historical evidence retained. A child had used dev-profile diagnostics; they are not canonical loaded release evidence.
- Runtime acceptance and production remain separate. Production trading_enabled=false. See newly generated cancel-diag receipts for actual Sandbox outcome, never historical full PASS.
