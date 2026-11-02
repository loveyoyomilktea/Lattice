# S1 native protection checkpoint persistence

## Interface (new Cache and PyCache exports)

```python
request_id = cache.request_protection_checkpoint(
    key, expected_version, version, payload: bytes, event: bytes,
    timeout_ms=5000,
)
confirmed_version_or_none = cache.poll_protection_checkpoint(request_id)
```

Rust Cache/CacheDatabaseAdapter expose equivalent methods with detached `Bytes`, explicit `timeout_ms`, and `anyhow::Result<u64>` / `anyhow::Result<Option<u64>>`.

- Request ID means accepted/enqueued, NOT durable/backend confirmation.
- Poll `None`: pending. `Some(version)` / Python integer: backend EVAL returned exactly requested version. Successful/failed received results consume the receipt; duplicate/unknown polls fail closed.
- Terminal backend failure, worker disconnect, timeout, unsupported/no database, invalid inputs and capacity exhaustion return errors (Python ValueError).
- Deadline 1..=5000ms, 16 in flight per original Redis database, <=1MiB combined payload/event per request, ASCII key <=256 bytes. Timed-out requests retain capacity until worker completion/disconnection; this prevents repeated timeout/refill from making the existing unbounded worker queue an unbounded protection payload queue.
- Caller must reconcile an unconfirmed timeout via existing backend read; timeout is NOT evidence the write did not commit. Receipts do not survive process restart. Request IDs are scoped to the original database owner; database replacement invalidates their ownership and callers must not mix handles across owners.

## Implementation scope

Only the assigned four Rust files plus this evidence directory changed by this subagent. Cache methods use `&self` without touching state generation. PyCache copies input bytes before enqueue and never moves/borrows Cache into a Python thread. Native owner uses `Mutex::try_lock` (never blocking acquisition) and std `try_recv`; Redis worker replies with `try_send`. Existing worker, ordering barrier, Redis key namespace and atomic CONTROL_SNAPSHOT_CAS reused. Existing synchronous control methods unchanged; new request/poll do not invoke them. No financing/HTTP/caller/commit/release/network changes.

## Actual validation

- Initial harness RED: exit 1, `AssertionError: native nonblocking mailbox missing`.
- Actual inline production mailbox extracted and compiled with standalone `rustc --test` (no Cargo): 3 passed. Covers pending/confirmed/consume-once, backend error/disconnect/version mismatch, capacity/deadlines/unsent cleanup and retaining capacity after timeout.
- Wire source guards passed (explicitly NOT compiled integration).
- `git diff --check` passed.
- Four assigned Rust files rustfmt formatted with skip_children=true. Stable toolchain warned that repository nightly-only formatting settings are ignored.
- Raw last local execution results: `local-results.json`.

## Parent gates outstanding

No Cargo check/build/test executed as instructed. Parent must compile common+infrastructure with Python feature, rebuild/install PyO3 and run `tests/test_protection_persistence_async_contract.py`; existing installed binary will not gain exports from source edits alone. Parent must run Redis integration (CAS success/conflict, timeout/unavailable, actual backend snapshot/event readback), and integrate caller polling before claiming hotpath or S1/B1 acceptance. The std-only test does not validate PyO3 or async_trait Send/Sync compatibility or real Redis confirmation. No readiness/freeze claim made.
