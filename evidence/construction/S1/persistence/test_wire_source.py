"""Source guards only; NOT a Cargo/PyO3 or Redis integration test."""
from pathlib import Path

root = Path(__file__).resolve().parents[4]
crates = root / 'vendor/nautilus-trader/crates'
cache = (crates / 'common/src/cache/mod.rs').read_text()
python = (crates / 'common/src/python/cache.rs').read_text()
redis = (crates / 'infrastructure/src/redis/cache.rs').read_text()
adapter = redis.split('impl CacheDatabaseAdapter for RedisCacheDatabaseAdapter {', 1)[1]
request = adapter.split('fn request_protection_checkpoint(', 1)[1].split('fn persist_control_snapshot(', 1)[0]
assert 'control_recv' not in request
assert 'recv_timeout' not in request
assert 'block_in_place' not in request
assert '.try_lock()' in request
assert 'PersistProtectionCheckpoint' in request
assert '.poll(request_id)' in request
owner = cache.split('pub fn request_protection_checkpoint(', 1)[1].split('/// Persists a control snapshot', 1)[0]
assert 'state_generation' not in owner
assert '.request_protection_checkpoint(' in owner
assert '.poll_protection_checkpoint(request_id)' in owner
assert 'Bytes::copy_from_slice(payload)' in python
assert 'fn poll_protection_checkpoint' in python
worker = redis.split('async fn handle_command(', 1)[1].split('async fn', 1)[0]
protection = worker.split('DatabaseOperation::PersistProtectionCheckpoint {', 1)[1].split('DatabaseOperation::ReadControlSnapshot', 1)[0]
assert '.arg(CONTROL_SNAPSHOT_CAS)' in protection
assert 'Instant::now() < deadline' in protection
assert 'confirmed == version' in protection
assert 'reply.try_send(result.map_err' in protection
print('PASS: native owner/worker/Python source guards (not compiled integration)')
