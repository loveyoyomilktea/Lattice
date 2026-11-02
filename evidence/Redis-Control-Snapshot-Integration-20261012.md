# Redis control snapshot CAS/read/event integration

Result: LOCAL_REDIS_INTEGRATION_PASS. This is a disposable backend integration result in the current Production host environment; it is not Production Cache durability, restart recovery, or trading lifecycle acceptance.

## Scope and provenance

Executed 2026-10-12 (UTC+08:00). Parent baseline HEAD: 7497d03d59bec70c4f7a696cc6e538e3fb515d80. Vendor HEAD: 493eda07fdb37b250c2801b13575362555f14338 with pre-existing dirty changes. No vendor, caller, wire, trading configuration, hot-membership source, or old evidence was changed. Only this report and new raw evidence are committed.

Test: `nautilus-infrastructure`, integration target `control_snapshot`, full test name `control_snapshot_cas_backend_read_and_event` in `vendor/nautilus-trader/crates/infrastructure/tests/control_snapshot.rs`.

Ignore declaration: `#[ignore = "requires disposable local Redis on port 16379"]`. The test fixes host 127.0.0.1, port 16379; uses TraderId CONTROL-TEST, random instance UUID and `use_instance_id=true`; uses a 60000ms normal-write buffer. Default cargo test skips the declared ignored test regardless of instance availability. Preserve this safety declaration and run it explicitly with `--ignored --exact`.

Source SHA256:
- test: c6f0ea41fd3641051976aa3b0d787ca84f091e8564a4b54505811e61af124497
- Redis cache implementation: 00d5c7dbdec6b63ce3295189012c9b7b37f44a630a10d39b13e6b8a495093451

Both hashes remained unchanged after execution.

## Isolation

Redis server 7.0.15. Independent instance PID 966104, bound only to 127.0.0.1:16379; protected-mode yes; separate directory /tmp/lattice-redis-cas-MHbN8G; save ""; appendonly no. Initial PING=PONG and DBSIZE=0. No credentials or production config read.

Existing 6379 instance PID 251764 remained listening before and after. Test and diagnostic Redis commands addressed only 16379. No FLUSHDB/FLUSHALL or commands were sent to 6379. This isolation is established by explicit endpoint/source/config, not by claiming a frozen snapshot of a potentially active production database.

After execution, independently scanned/read all 8 disposable keys (raw values recorded as hex). Shutdown used `redis-cli -h 127.0.0.1 -p 16379 SHUTDOWN NOSAVE`. Follow-up socket readback showed 16379 absent and 6379 still listening with PID 251764. Temporary config/log evidence is retained; no Redis data file persistence enabled.

## Execution

Working directory: /root/lattice-native-integration/vendor/nautilus-trader

```sh
CARGO_TARGET_DIR=/root/lattice-native-integration/runtime/nt-source-p9/target \
PYO3_PYTHON=/root/lattice-native-integration/.venv-nt-wheel/bin/python \
RUSTUP_TOOLCHAIN=1.98.0 CARGO_BUILD_JOBS=1 \
cargo test -p nautilus-infrastructure --test control_snapshot \
  --no-default-features --features redis -- \
  control_snapshot_cas_backend_read_and_event --ignored --exact --nocapture
```

Exit code 0. Test output: `1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out`. Build 1.45s, test 0.01s. Raw log SHA256 dd8cf1ecbab5ec8c1330991e705c6e9f9ae3ba68d27f51cf7e1f4f9042827230.

## Observed semantics

### CAS

- Missing snapshot + expected_version=None creates version 1 and returns 1.
- Existing snapshot + expected_version=None rejects attempted version 2 creation.
- Existing version 1 + expected_version=9 rejects attempted version 10 update.
- Matching expected_version=1 updates snapshot to version 2 and returns 2.
- Separate key accepts u64::MAX (18446744073709551615) and reads it exactly; version is stored as decimal text, avoiding Lua floating-point conversion.
- Corrupt snapshot containing `invalid` causes both read and create-CAS to fail.
- Source uses one Redis EVAL with version-string comparison and one MSET of snapshot/event. This supports atomic compare/write visibility. The test does not exercise simultaneous independent writers or prove single-owner lease/fencing.

### Read

- Absent snapshot returns None.
- Payload `00 ff 0a` followed by `snapshot` round-trips exactly as binary bytes with version 1.
- Normal `cache.add("universe", "unconfirmed")` does not replace the control snapshot readback: read still returns version 1 and the confirmed binary payload.
- After CAS update, read returns `(2, b"removed")`.
- Backend format is decimal version + newline + uninterpreted payload. Read uses native backend GET of the control snapshot key, not the ordinary general cache value.
- Control read/write drain preceding buffered normal writes; despite 60000ms normal buffer interval, backend `general:queued` contains `barrier` when asserted. This is evidence for prior-write ordering in this test, not a claim of crash-safe flush confirmation.

### Event

- Event is a version-addressed Redis string key, not Pub/Sub and not a Redis Stream: `<trader_key>:control:<key>:event:<version>`.
- Successful version 2 event reads exactly `removed-event`.
- Failed expected_version=9/version=10 CAS leaves event:10 absent.
- Independent post-test backend read confirms event:1 remains `added`, event:2 is `removed-event`, current snapshot is `2\nremoved`; historical version 1 event is retained after update.
- Snapshot/event are written by the same MSET inside EVAL. Event payload is caller-supplied bytes; this test proves no delivery/consumer checkpoint semantics.

## Limits and reproducibility

RDB and AOF are disabled deliberately for disposable isolation. This run establishes live backend CAS/read/event behavior, not fsync, power-loss durability, restart recovery, production namespace wiring, hot removal, or order lifecycle acceptance. No production trading commands were executed and no build artifact was rolled back.

To reproduce, first verify 16379 is unused; start a new isolated Redis with the included configuration adapted to a fresh temporary directory; require PING=PONG and empty DBSIZE; run the exact cargo command above; record result/readback; stop only that temporary instance using explicit 16379 SHUTDOWN NOSAVE. Never repoint this fixed-port test to 6379.

Raw evidence directory: `evidence/redis-control-snapshot-20261012/` (test.log, redis.conf, backend-readback.json, isolation.txt).
