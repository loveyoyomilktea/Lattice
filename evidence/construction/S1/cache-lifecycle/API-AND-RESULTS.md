# S1 Cache checkpoint receipt lifecycle audit — 2026-10-21

## Scope / outcome

Task: isolate outstanding checkpoint read/write receipts when `Cache::reset` or `Cache::dispose` runs, without changing database owner/mailbox capacity semantics. Audit completed; no implementation or tests were landed because the current checkout cannot satisfy the explicit edit boundary and working-tree safety requirements.

## Exact API inspected

- `crates/common/src/cache/mod.rs`
  - `Cache::request_protection_checkpoint_read(&self, key: &str, timeout_ms: u64) -> anyhow::Result<u64>`
  - `Cache::poll_protection_checkpoint_read(&self, request_id: u64) -> anyhow::Result<database::protection_checkpoint::ReadStatus>`
  - `Cache::request_protection_checkpoint(&self, key: &str, expected_version: Option<u64>, version: u64, payload: Bytes, event: Bytes, timeout_ms: u64) -> anyhow::Result<u64>`
  - `Cache::poll_protection_checkpoint(&self, request_id: u64) -> anyhow::Result<Option<u64>>`
  - `Cache::reset(&mut self)` increments ordinary `state_generation`, clears cache state, and invokes `clear_index` (increments ordinary generation again); database adapter remains in place.
  - `Cache::dispose(&mut self)` calls `reset`, then `database.close()`; adapter remains stored.
- `crates/common/src/cache/database.rs` (read-only audit; prohibited for edits)
  - `CacheDatabaseAdapter` exposes request and poll methods above.
  - Existing `database::protection_checkpoint::Mailbox` owns the receipt map (`BTreeMap<u64, Pending>`), request IDs are process-wide unique; its pending capacity and unknown-result latch reside there. Expired receipts retain capacity while worker may still be active. Reset does not reach into this map.
- `crates/common/src/python/cache.rs`
  - Python Cache wrapper methods delegate directly to these Cache APIs; no independent receipt identity map.

The underlying adapter receipt ID is the authoritative identity. Correct Cache-layer isolation would require storing `receipt_id -> Cache lifecycle epoch` per Cache; poll checks the stored epoch before delegating. Ordinary `state_generation` is unsuitable because unrelated valid state mutations advance it. Epoch changes must not delete adapter/mailbox pending entries or free capacity. Cache reset can admit new requests only as permitted by the same adapter/mailbox lifecycle/latch; no replacement owner should be introduced.

## Why no RED→GREEN was performed

The task specifies edits exclusively to NT `common/src/cache/mod.rs` and `common/src/python/cache.rs` (plus necessary cache tests), with evidence under the parent repository. The actual NT source lives at `/root/lattice-native-integration/vendor/nautilus-trader`, a nested git checkout. Before work, parent repo had unrelated modifications and untracked evidence; nested NT checkout had pre-existing modifications to `crates/adapters/binance/src/futures/execution.rs`. The requested evidence is outside the permitted source edit set only if treated as parent evidence, but safely adding it is blocked because the nested checkout was dirty and ownership of its active changes is unknown. No test edits or production changes remain from this task.

Therefore strict TDD could not be honestly completed: there is no observed expected RED, no GREEN, and no compile/test execution. The next safe step is to have the parent owner confirm/cleanly isolate the nested NT worktree (or provide a clean worktree), then add an actual Cache adapter-backed behavior test first, run it RED, implement the epoch map, and run GREEN.

## Verification / unverified

- Read-only source/API audit only.
- No Cargo command, compile, or tests executed.
- No verified behavior for stale read/write rejection, reset new-request acceptance, dispose rejection, receipt-ID preservation, or mailbox capacity retention.
- No Redis/HTTP/database implementation changes; none were made.
- Parent working tree and nested NT pre-existing modifications were not changed by this task.
