# NT native readback provenance capability

Scope authorized for this slice: native scoped wire, native reconciliation receipt surface, canonical wheel activation, signed fresh entry preflight, multi-instrument coverage. Order-enabled E2E is excluded and depends on separate bounded termination and on_stop reduce-only flatten guarantees. Private configuration files, supervisor, and on_stop flatten behavior are unchanged.

## Ownership and callers

Canonical path: RuntimeUniverse -> admission -> NT LiveNode/Data/Execution -> reconciliation.

Native query path: LiveNode -> ExecutionEngine::generate_mass_status_for_instruments -> ExecutionClientAdapter -> ExecutionClient trait -> BinanceFuturesExecutionClient. Binance owns request signing, HTTP transport, and parsing; the project adds no REST client or parser.

Historical startup reconciliation keeps generate_mass_status, including historical fill semantics. After portfolio initialization, before start_trader, LiveNode performs a separate scoped remote snapshot. LiveNodeHandle.entry_preflight_receipts() exposes a detached mapping with phase PRE_ENTRY. This mapping remains independent of LiveNodeHandle.reconciliation_receipts(), which exposes terminal snapshots after residual handling and before disconnect.

Binance scoped snapshots query ordinary open orders, open algo orders, and position risk for every configured instrument. Completed adapter queries attach BINANCE_FUTURES_SIGNED_HTTP provenance. Receipt request and receive timestamps are measured at the actual Node query boundary. Exact configured coverage, failures, raw reports, client/account/report identity, and unexpected instruments are preserved. A complete report and a clean report are separate predicates. Each hedge position is checked independently; quantities cannot cancel through netting.

## Canonical entry gate

The existing strategy entry caller consumes entry_preflight_receipts before submitting entry, validates signed provenance and BINANCE/BINANCE-001 identity, exact all-symbol coverage, complete reports, request/receive boundaries, and zero remote orders/positions. It also checks current local per-instrument open orders, positions, and inflight orders. Cache observations alone cannot pass remote preflight.

A pre-entry snapshot is valid for at most five seconds from request to entry consumption. An expired snapshot fails closed. This slice exposes a startup snapshot; it does not provide a periodic or asynchronous per-cycle refresh API. Later entry cycles outside the validity window remain blocked until a separately implemented native refresh caller obtains another snapshot. This limitation must not be represented as continuous lifecycle readiness.

## Read-only verification

Existing canonical entrypoint:

    .venv-nt-wheel/bin/python app/lattice_live.py --config config/testnet.json --run-data-only --verify-native-readback

This option uses the existing read-only LiveNode and Strategy, configured multi-instrument reconciliation scope, and its existing bounded read-only shutdown. It forces trading_enabled=false in memory, preserves the private file, captures PRE_ENTRY at Strategy.on_start, and captures TERMINAL after node.run_async completes and before disposal. It submits no orders and proves no flatten or order lifecycle.

## Evidence

Source base: 9a34c92e8db532a0f463a76c0d65580ea8a4881a.
Restored prior vendor draft: 21999f06df0a12a650facb38df481d8b157480f0.
Current native revision: 8380258e20f8e4f2ba4840e2b823376589551b5d (includes shared LiveExecutionClient scoped forwarding).
Project caller revision: eed8babb79b1c684fdc5e7a27002eeb446154b4c; entry implementation commit 08af555fecb0086a4c1aeca72c1f775b92386c06.

Final verification: canonical wheel load PASS; ETHUSDT and SOLUSDT PRE_ENTRY and TERMINAL signed clean proof PASS, runner exit 0, orders_submitted=0. Project suite after canonical installation: 210 passed. Broad Node suite remains 236 passed / 1 logger-collision failure; exact isolated logger test passed. Full vendor patch and hashes are retained under docs/nt-native-readback/PROVENANCE.json. The first wheel/read-only failure identified missing shared-client forwarding and remains historical evidence; no compiled artifact was rolled back.

Build, activation, hashes, exact exits, tests, and read-only venue result are recorded in the additive capability provenance receipt. Prior failed/rolled-back evidence is preserved unchanged. Compilation artifacts are retained, including partial output, and are not rolled back when verification fails.
