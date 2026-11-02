# Multi-symbol canonical lifecycle STEP 1

evidence_class=HISTORICAL_ONLY
source_revision=6de5fa69465243cdd25b210da7c458f74d6c5344
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

Revision baseline: `6de5fa69465243cdd25b210da7c458f74d6c5344` (worktree intentionally uncommitted).

## Owner and caller

`app/lattice_live.py:run_order_lifecycle` remains the single canonical caller and constructs one NT `LiveNode` and one `BoundedOrderLifecycleStrategy`. Rust `lattice-runtime::lifecycle::CanonicalLifecycleRouter` owns the immutable instrument whitelist, strategy identity, pre-submit client-order registration, instrument/client-order/strategy routing, sticky account new-entry blocking, and per-symbol terminal admission. PyO3 exposes this owner as `lattice_py.CanonicalLifecycleRouter`; Python only wires NT callbacks and keeps per-symbol observation references. NT Cache and Portfolio remain authoritative for orders, fills, positions, and exposure.

Each callback validates instrument plus client order ID and strategy before mutation. Position callbacks additionally validate the NT cached position and opening entry order. Unknown/conflicting events fail closed for new entries while known cleanup routes remain available. Exposure queries filter NT cache by instrument (including foreign same-symbol exposure, to avoid hiding account risk); lifecycle ownership checks validate strategy. Pending exposure uses native `leaves_qty`. Socket transport is shared, while reconnect history and timers are symbol-scoped.

## STEP 1 boundary

Multi-symbol `run_order_lifecycle` is deliberately blocked before imports, native status/risk requests, venue admission, LiveNode construction, or network activity with `BLOCKED_MULTISYMBOL_STEP2_TERMINAL_AGGREGATION`. This prevents the legacy single-strategy receipt/readback path from reporting a false multi-symbol PASS. Single-symbol compatibility remains available through the same canonical path.

The native Binance instrument-status and position-risk snapshots are collected for the explicit symbol set; every symbol must have `TRADING` status and finite positive max notional before its context can admit an entry. No Testnet/network run was performed.

## Remaining STEP 2 blocker

STEP 2 must aggregate all-symbol terminal/error/timeout/reduce-only flatten/reconciliation/readback state and receipts, including late-cycle order identity retirement and full shutdown semantics. Until then, no multi-symbol venue lifecycle is authorized.

## Evidence

- Initial RED focused routing run: 4 failed, exit 1, because the native router was absent and the existing single-symbol guard rejected the requested scope.
- Final canonical tests: 89 passed, exit 0; parent final full suite after review fixes: 158 passed in 15.56s, exit 0.
- Independent review findings resolved: Rust control fields made private, public Default removed, detached Rust snapshot includes strategy identity; admission/preflight include foreign same-instrument account state; reconnect request deduplication is symbol-scoped. No additional venue lifecycle evidence is claimed.
- Parent workspace clippy (`--locked --no-deps -- -D warnings`), self-containment guard and final compileall/diff checks: exit 0. Vendor dependency warnings remain unchanged.
- Rust `cargo test --offline -p lattice-runtime`: 11 tests passed, exit 0.
- `compileall`, scoped rustfmt check, and `git diff --check`: exit 0.
- Active PyO3 alias SHA-256: `2fe697fcc23bf2b7024572c8166904576ea0e9380c17a572702289c3f19695cc`; build artifact SHA-256: `2fe697fcc23bf2b7024572c8166904576ea0e9380c17a572702289c3f19695cc`. The alias was rebuilt and read back after build.
- Detailed command logs and worktree hashes: `.evidence-local/multisymbol-step1/verification.json`.
