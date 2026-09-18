# Local production-like configuration

This directory is a **safe template**, not a deployment or a credential store.

- `production-like.json` defaults to `trading_enabled=false`.
- Endpoint/account/credential fields are names and paths only; no secret is read or embedded.
- Testnet and production-like endpoint/account namespaces are intentionally separate.
- Replace values only in a host-local, permission-restricted file; do not commit credentials.
- The local gate keeps `PRODUCTION_LIKE` and `NOT_READY` as explicit labels.

The service template starts in read-only mode and is not enabled by this repository.
