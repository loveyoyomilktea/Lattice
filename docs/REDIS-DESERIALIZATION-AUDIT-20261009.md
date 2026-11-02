# Redis Currency Deserialization Audit

Status: DIAGNOSED / CLEANUP_INEFFECTIVE / BLOCKED_NATIVE_PERSISTENCE_CONTRACT
Base revision: ce4a1069d939ceec79c14ff2a23969b096bd03a5

## Exact symptom

The task2 observation stderr contains 1011 unique failed records: 495 currencies and 516 instruments. Examples: currency SENT, BROCCOLIF3B, ZEN; instrument ZENUSDT-PERP.BINANCE, HOOKUSDT-PERP.BINANCE. The error is `Failed to convert value to target type: Unknown currency: <code>`.

Redis namespace: trader-LATTICE-001. Observed inventory: 531 currency keys, 602 instrument keys, 5 order keys, 5 snapshot keys, 4 index keys, 1 account, 1 actor, 1 strategy. No position key was observed. Metadata outside configured symbols is not inherently invalid.

## Root cause and owners

Pinned NT: 4578d5f7da8cc2041a893599f7159c469aeee791.

- crates/model/src/types/currency.rs:301-317 serializes Currency as its code only and deserializes via strict process-local CURRENCY_MAP lookup.
- crates/infrastructure/src/redis/cache.rs:1613-1622 persists currencies and instruments via that serializer.
- crates/infrastructure/src/redis/queries.rs:297-399 logs failed currency/instrument deserialization and omits failed records.
- crates/infrastructure/src/redis/cache.rs:1326-1347 loads currencies and dependent instrument/account/order/position records concurrently.
- crates/common/src/cache/mod.rs:2324-2347 assigns the already loaded maps; it cannot reconstruct metadata lost from the Currency payload.

AOF example currency payload is the valid JSON string `"ZEN"`. The corresponding CryptoPerpetual payload references ZEN as base currency, USDT as quote and settlement currency. These are current native serializer shapes, not proof of a corrupt or foreign-version payload. Unknown registry entries at cold startup prevent reconstruction. Merely sequencing existing code-only currency deserialization first is insufficient: it still cannot reconstruct an unknown Currency.

## Writer and time provenance

The current canonical Binance catalogue/NT cache persistence chain is an observed writer: after deleting the failed keys, the next canonical startup repopulated the inventory to 531 currencies and 602 instruments. The following fresh-process startup reproduced exactly 1011 errors.

The Redis incremental AOF starts from a base RDB created 2026-10-07 18:46:42 +0800. Read-only RESP parsing observed 23449 instrument SET commands and 19341 currency SET commands at the inspected snapshot. AOF does not record client identity or individual command timestamps. Instrument ts_event/ts_init in the ZEN example are epoch zero, not write timestamps. Exact first-write time/process for each historical key is NOT_PROVEN; file mtime is not used as that proof.

## Cleanup already performed and correction

One DEL removed exactly the 1011 keys named in the original failure log (495 currency + 516 instrument keys). The command returned 1011; immediate exact-key readback found zero remaining. ETHUSDT/SOLUSDT instrument keys remained present and order key count remained 5. No orders, snapshots, account, indices, actor, strategy or private configuration were deliberately deleted. Key manifest: runtime/redis-invalid-keys-20261009.json.

This deletion was based on an incorrect initial inference that failed metadata was stale/invalid. That inference is withdrawn: dynamic catalogue metadata is re-created by the current native writer and is not proved invalid by a failed cold-registry lookup. No further cleanup is justified. The metadata was automatically repopulated by the normal native catalogue; no manual restoration or fabricated metadata was used.

## Actual verification

- runtime/redis-deserialization-20261009/startup.stdout.log and startup.stderr.log: after deletion, process exit 0, stderr empty, zero orders, signed terminal remote_zero_verified=true. This is transient and NOT a repair PASS.
- runtime/redis-deserialization-20261009/restart.stdout.log and restart.stderr.log: next fresh process exit 0, but 495 currency + 516 instrument errors reappeared. Receipt status PASS_TESTNET_ZERO_POSITION_TERMINATION and errors=[] do not prove Redis persistence health.
- Both used canonical app/lattice_live.py --config config/testnet.json --run-order-lifecycle --verify-zero-position-termination. No order was submitted; no task5/6 acceptance is claimed.

## Required persistent repair

Fix the native Redis persistence contract to store complete validated Currency metadata (code, precision, iso4217, name, currency_type), restore/register those definitions before dependent records are decoded, and specify fail-closed migration of legacy code-only payloads using authoritative native metadata. Do not change generic Currency serde globally without evaluating all other consumers. Do not guess precision from symbol names, suppress logs, disable cache loading, delete metadata on every startup, or use permissive unknown-currency fabrication.

This requires a reviewed native source change plus an artifact containing the fix. The current user boundary forbids wheel changes. No vendor/source/wire/app/test/private-config edit or build was made in this Redis task. Native repair and cold restart acceptance remain BLOCKED pending permission to change that boundary.

## Preservation

config/testnet.json SHA256: 538f80517ab24522f1696e78f24de8ef474f32766037aa7a879ca8fec46f7c5b
Old untracked evidence SHA256: 8b180cb50b53cf525f30f2b21c8a9f81e2bef73d26ec85071368f5e49875a36b
Lattice canonical artifact SHA256: a8e113346676fd59c6da0465246a780690611fa0b86719825cfb64f5ddb1778c
NT loaded artifact SHA256: ea5219d5b86cdf177ad7c946aff6ca47ac15b6f1ba5a6241bd3165d691613103
All four hashes were read back unchanged after the cleanup/repopulation/restart observations. Compilation artifacts were not rolled back.
