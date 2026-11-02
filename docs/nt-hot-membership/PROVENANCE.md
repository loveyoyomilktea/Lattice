# Native hot-membership vendor provenance

This is a staged local vendor patch series, not upstream acceptance or Production validation.

Base NT revision: `493eda07fdb37b250c2801b13575362555f14338`.
Patch 1 NT revision: `b1749194896b7bb9ad63bcd6faa063a3e49d42cc`.
Patch 1 tree: `e5b2b6d1f06a3ea55db090163186227a855f1652`.
Patch file: `0001-callback-barrier.patch`.
SHA256: `b143e23cd7f003d97206a2b7d792f764fbfcff9922ef5e6bbcff2c1b01ce8c31`.

The parent commit containing this document pins the NT submodule to patch 1.
Apply with `git am 0001-callback-barrier.patch` from the exact base revision.
The patch preserves the existing local commit attribution; no upstream submission is made.

Patch 1 supplies shared producer send/fence serialization, a FIFO marker and real runner-consumption receipt. It does not supply complete Binance producer coverage or scope retirement publication. Historical callback-consumption failure is still under diagnosis. No new canonical wheel has been loaded for this revision.

Other NT worktree changes remain uncommitted at this checkpoint: Cache/Redis control snapshots, Binance readiness/subscription receipts, execution scope/retirement and Python node APIs. They are not reproduced by this patch. Therefore this checkpoint is reproducible only for patch 1, not a complete hot-membership delivery.

## Patch 2: retirement entry fence and query contracts

Base: `b1749194896b7bb9ad63bcd6faa063a3e49d42cc`.
Revision: `56ea5bffcbd5419e871b604523a468b380842c6d`.
Tree: `a0ef712605d2fc74bd905733f23d1a20bce601a1`.
Patch: `0002-retirement-entry-fence.patch`.
SHA256: `a949b7987aaae571db61125f31907f2ddbed2c1e35dd6acf656db1a6d2344985`.

Real owner entry denial precedes risk dispatch; atomic order lists are denied together, while reduce-only cleanup and cancellations remain allowed. Target query/idempotency and scoped refresh contracts are included. Stop-refresh ERROR and actual STALE_SCOPE remain distinct. Logger capture test is isolated in a child test process with all original assertions retained.

Validation: `cargo test -p nautilus-live --lib --locked` on the current worktree: 417 passed, exit 0. Previous run 412 passed/3 failed remains in `lattice-live-suite-current.log`; successful run in `lattice-live-suite-repaired.log`. The successful build also included the pending prepared-cache/common DataClient interfaces, so it is not a clean-checkout compile proof of patch 2 alone. Python node wire and remaining dependencies will be pinned in subsequent slices. Complete scope shrink still blocked by producer identity/coverage and execution ingress/proof publication; this commit does not claim that capability.

## Patch 3: native control snapshot API

Base: `56ea5bffcbd5419e871b604523a468b380842c6d`.
Revision: `dd4b1e7a56849856c00735528704b867da82b566`.
Tree: `66c70bdd364ab20f2406ad8c148197a5fab137b4`.
Patch: `0003-control-snapshot.patch`.
SHA256: `e7cf0fb8c3fa13d3d96e858fae3a357f730acf747aa8d64c6474df5948328b2d`.

Preserves native Cache/Python CAS and exact backend readback plus Redis queued-write barrier, atomic version snapshot/event keys and explicit error semantics. Existing disposable Redis evidence commit `16c331ace67678b77c2d02b06da4f5a1ddfb7fd3` records the actual integration execution, 1 passed/0 ignored. No new Redis production writes are performed by this preservation commit. Current live lib suite compiled against this source, 417 passed. Python extension export and wheel loading remain pending; source exports do not prove current loaded Cache capability.

## Patch 4: prepared canonical Cache

Base: `dd4b1e7a56849856c00735528704b867da82b566`.
Revision: `c3df0004833d2080a7cc1e6101cba585876d8840`.
Tree: `c94dc8be33e90cbd2b3d798c8e05271e8b5e3e53`.
Patch: `0004-prepared-cache.patch`.
SHA256: `af984c31b25047aa9843f857e03d6b5a7f659a55062d0e1eafa250f3018d5cb6`.

Builder prepares its single native Cache and transfers the same Rc to the kernel; prepared configuration/instance/factory identity cannot change. It does not load execution state or flush persistent data. `test_prepared_cache_is_reused_by_kernel` and identity-mutation test executed in the repaired live suite, 417 passed. Python prepare_cache wrapper exists as an uncommitted dependency and is not yet loaded. Kernel-specific tests and factory failure/retry path still require targeted validation. This slice does not prove startup Redis restoration or Production capability.

## Patches 5 and 6: data membership futures and Binance producers

Patch 5 base `c3df0004833d2080a7cc1e6101cba585876d8840`; revision `2b369bceba18d0b4ccb239bb5c44e8cfaca431d7`; tree `499cf2de7c97f4dd4715a17c72d7a574047d5bf2`.
File `0005-membership-futures.patch`, SHA256 `6332ddf2c66e66ebe348bd43e869bfdeb476e9b25776083a26834988289f4ca4`.

Patch 6 base `2b369bceba18d0b4ccb239bb5c44e8cfaca431d7`; revision `3fa977e8f066b417cde56a92bc49b26b2e3db32c`; tree `a40d5b5c66ee6a64b6f5164be78f4421b758bac4`.
File `0006-binance-producer-coverage.patch`, SHA256 `5a05fd1b4e0996085d8fa0af3d27475305a77cf6fbb6232f9401a889cc561c1a`.

Canonical adapter exposes owned futures rather than retaining the DataEngine borrow across network waits. Binance prepare refreshes metadata/parser readiness and confirms actual subscribe ACKs. Fence validates issued native identities, unsubscribes all assigned streams for that instrument in both pools, waits for FIFO ACK drain and fences the entire instrument producer. WS ingress carries its captured generation; HTTP bootstrap/history and polling capture generation before awaiting. Other members remain active. Re-add cannot reuse the retired epoch. Legacy single-receipt fence helpers are not complete retirement proof and must not be used by the canonical owner.

Actual Cargo `nautilus-binance --lib`: 988 passed/0 failed/exit 0, including loopback prepare/fence/re-add and sending-connection replacement rejection. Log `binance-membership-final.log`. Earlier failures (missing epoch_builder selection, fixture fields, visibility, SetClient ordering) are preserved in temporary build logs and were diagnosed before green. No external venue requests or credentials were used. Loaded wheel and native retirement publication are still pending. Python feature compile currently runs; no Production claim.

## Patch 7: producer defect regressions

Base `3fa977e8f066b417cde56a92bc49b26b2e3db32c`; revision `689ba10d88ffb468660c147907534b36cb4097bd`; tree `1e1b4c6463fd7732b162c2f784abfc2bdb9dd5a8`.
File `0007-producer-defects.patch`, SHA256 `ca96b4f2a157782e82a6acd8b800b62ec86932494ccfef924cc1be0012d46327`.

Fixes stale snapshot-error buffer deletion by generation, caches instrument status only after successful native delivery, and separates retained membership authority from 256-entry diagnostics. Both registries are updated on ACK/consumption/invalidation; native receipt identity retained by an owner survives diagnostic eviction and unretained identities are collectible. The actual eviction regression was RED in complete adapter library testing: 990 passed/1 failed (`native receipt evicted`). After implementation: 991 passed/0 failed/exit 0. Logs `lattice-producer-defects-current.log`, `lattice-producer-retention-full.log`, `lattice-receipt-retention-green.log`.

Coverage remains PARTIAL: failed/partial prepare recovery and reconnect reauthorization are not closed by these fixes. The new wheel is not built/installed. No Production requests occurred.

## Patch 8: pending membership and native execution owner

Vendor commits `5ca7a1922920702b120a33a5c4dd8c3b4866bf5e` and `aa0d2032f0e36a6f990e92635d229e73558144a0`; parent pin `b24bb15`. Patch `0008-native-execution-owner.patch` SHA256 `2f1589eeabecfef0fca7b0314745f1bec012a668158535daf4d8892c5a173972`.

Patch 8 retains pending membership state before network mutation and adds bounded partial-prepare cleanup/recovery, reconnect receipt reauthorization, and full Binance USER ingress generation binding. It adds execution-owned metadata readiness, target pending-task accounting, target submit/modify fencing, FIFO owner-consumed ingress markers, query-after-fence retirement proof, and single-use native scope publication. No REST/second runner/credential path was introduced. The exact query self-invalidation RED was `retirement_query_reacquires_ingress_after_native_task_invalidation`: 1 failed/433 filtered because the first ingress marker was invalidated by the native signed query; after recapturing a bounded post-query marker, it passed. Current source full suites: live `434 passed`, Binance `995 passed`; current loaded pre-Patch-8 wheel is not evidence for these changes.

Source/caller tests: partial recovery `1 passed`; combined caller hot-add/recovery/remove `76 passed`; full Python suite before Patch 8 wheel rebuild `588 passed, 47 subtests passed`. These are local evidence only. The current source still requires a new wheel build/install/load verification. Production remains NOT_RUN; all five scenarios remain gated on fresh signed preflight, loaded owner proof, exact scope/readback and production authorization.
