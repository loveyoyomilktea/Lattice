# S1 async protection checkpoint read: isolated TDD handoff

Status: parent explicitly released compile-input edit lock; integrated ONLY the four approved production files. Full dependency/Python/Redis typecheck remains PENDING (no cargo invoked).

## Intended production API (same four approved files)

- common/src/cache/database.rs: extend existing protection_checkpoint::Mailbox with request_read(timeout_ms), poll_read(id); add ReadStatus::{Pending, Missing, Present { version: u64, payload: Vec<u8> }}. Add CacheDatabaseAdapter::request_protection_checkpoint_read(key, timeout_ms) -> anyhow::Result<u64> and ::poll_protection_checkpoint_read(id) -> anyhow::Result<ReadStatus>, unsupported backends error.
- common/src/cache/mod.rs: forwarding APIs with existing ASCII/key <=256 validation and deadline validation; do not mutate Cache/generation/control state.
- common/src/python/cache.rs: matching request method, same-thread short Cache borrow only; poll maps explicit native status to ("pending", None, None), ("missing", None, None), ("present", Some(version), Some(PyBytes)); errors raise, no Python worker thread borrowing Cache.
- infrastructure/src/redis/cache.rs: add ReadProtectionCheckpoint { deadline, reply } DatabaseOperation and worker dispatch; use existing database.protection_checkpoints mailbox and existing tx worker. Add operation to exhaustive dispatch/no-buffer pattern. Read SAME `{trader_key}:control:{key}:snapshot` CAS namespace with remaining deadline; flush earlier buffered commands before query. Use bounded atomic Redis read (STRLEN plus GET in one Lua invocation, rejecting > MAX_BYTES+21 BEFORE allocating response), decode same version-newline wire format, convert detached Bytes to Vec for reply. Corrupt/zero-version/oversized/backend/timeout/disconnect are errors, not Missing. Missing means successful Redis absent result only. Sending failure calls cancel_unsent.

## Actual isolated code

`.evidence-local/s1-read-mailbox.rs` contains the original production std-only mailbox copied outside module trees, then the read extension. This tested module was subsequently integrated into common/src/cache/database.rs after explicit parent permission. Existing writes and new reads share one 16-slot map and one process-unique receipt allocator; operation-specific receiver enum prevents polling a read as a write or consuming a write via read poll. Deadline remains 1..=5000ms. Expiry cannot release capacity until worker finishes/disconnects. Present payload <=1MiB and version >0 validated at receipt boundary.

## Actual commands/results

Command: `rustc --edition=2024 --test .evidence-local/s1-read-mailbox.rs -o .evidence-local/s1-read-mailbox-test && .evidence-local/s1-read-mailbox-test`

- RED #1: runtime assertion failure: `read_pending_missing_present_are_distinct_and_consumed_once`, unwrap Err("async checkpoint read not implemented"); 4 passed, 1 failed, exit101.
- GREEN #1: after shared-reservation/read-status implementation, 5 passed, 0 failed, exit0.
- RED #2: `invalid_read_results_fail_closed_never_missing`, assertion `invalid read cannot mean absent or present`; 5 passed, 1 failed, exit101.
- GREEN #2: after version/payload validation, 6 passed, 0 failed, exit0.
- Added regression tests for pre-existing identity/boundary behavior; final command additionally `--deny warnings`: 8 passed, 0 failed, exit0.

Final tests:
1. read_pending_missing_present_are_distinct_and_consumed_once
2. invalid_read_results_fail_closed_never_missing
3. read_owner_and_operation_identity_are_isolated
4. reads_share_write_capacity_and_expired_worker_retains_its_slot
5. receipt_is_pending_until_real_confirmation_and_consumed_once (original)
6. failures_disconnect_and_wrong_versions_never_confirm (original)
7. stale_receipt_cannot_resolve_on_replacement_owner (original)
8. capacity_deadlines_and_unsent_cleanup_are_bounded (original)

No cargo, wheel, network, commits, HTTP or financing edits. Production integration completed; Redis end-to-end verification and full dependency typecheck remain PENDING. Parent's currently tracked construction/adapter changes were not touched.
