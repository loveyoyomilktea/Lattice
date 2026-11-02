# Redis Currency Persistence Migration Contract

Native owner: NT Redis cache boundary; generic model Currency serde remains code-only for other protocols.

Version 1 Redis currency record contains version, code, precision, iso4217, name, currency_type. Restoration validates native Currency metadata and key identity, rejects registry conflicts, and registers currencies before instruments/accounts/orders/positions/synthetics are deserialized. No guessed unknown currency is permitted.

Legacy code-only payloads contain insufficient metadata to reconstruct a previously unregistered currency. Already registry-known codes remain readable for compatibility. Unknown codes are explicitly unrecoverable without authoritative native definitions; they must not be invented or deleted merely to obtain a clean startup.

For this deployment, one-time migration uses the existing NT Binance Futures Testnet catalogue API to obtain native instrument currency objects. The upstream Binance parser calls Currency::get_or_create_crypto for newly seen assets, using its existing 8-decimal model convention. Migration preserves that original native writer definition; it does not claim exchange-authoritative currency precision. The Redis decoder must never call get_or_create_crypto or infer metadata from a code. All existing currency keys must be covered before writes begin. The new native Redis add_currency method serializes those objects to version 1. Python orchestrates only; it does not construct Currency definitions, implement serializers, or decode instruments. Migration writes no instrument/order/position/account record and deletes no key. Protected-record DUMP hashes and all currency payloads are read back after the queued writer completes.

A successful migration alone is not cold-start acceptance. Verify the installed canonical wheel/native import and then run two separate fresh-process canonical read-only startups, requiring zero currency/instrument deserialization errors, exact process exit 0, no orders, and native signed terminal clean. Each process must restore its own registry from Redis rather than relying on the migration process's registry.

The prior diagnostic cleanup manifest has 1011 keys. Before migration, exact-key EXISTS verified all 1011 were automatically repopulated by the normal native catalogue; no manual reconstruction or deletion is required. Current catalogue returned 602 instruments and 531 complete currencies and covered all 495 previously unknown currency codes.

This task does not accept Task5 Redis initialization or Task6 nonzero order/position restart recovery. It closes only the native currency persistence prerequisite.
