# Crypto perpetual Testnet order validation

Canonical configuration remains private `config/testnet.json` (0600, ignored); no credentials committed. Changed scope from TradFi20 to ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT, ADAUSDT, LINKUSDT, AVAXUSDT, LTCUSDT, DOTUSDT, BCHUSDT. Fresh public Testnet metadata explicitly reports TRADING/PERPETUAL/COIN; quantities calculated with Decimal against each instrument's own venue minimum quantity/notional/step. Quote gamma/kappa initial values and unit provenance, signals, runtime and credentials preserved. No safety threshold weakened.

Evidence: `evidence/crypto-perpetual-validation-20261011T050153Z/summary.json`. Exercised HEAD143a681 with pre-existing dirty app worktree; source/artifact hashes recorded separately. Fresh canonical signed preflight exit0; one canonical LEGACY order lifecycle with90s external bound; independent fresh canonical signed post-readback exit0. No additional order attempts.

Actual NT Strategy events prove7 unique maker entry IDs with Submit->Accepted->Canceled, across DOT/XRP/AVAX/ADA/LINK/BNB/BCH. All observed entry initialization records post_only=true, reduce_only=false. No fills. ETH/SOL/LTC had no submit event and no final runner receipt; their exact blockers are unresolved. QUOTE_SPREAD_EXCEEDS_MAX raw-log occurrences0 (not a fabricated full callback error-counter receipt). All7 observed orders reached canceled terminal state. Signed post-readback exact configured10 scope remote zero. Config restored byte-exact to closed crypto configuration; no runtime credential changes.

Overall PARTIAL_TESTNET_ORDER_ACCEPT_CANCEL_OBSERVED: external exit124, no autonomous complete-cohort exit/final runner receipt, no fill. Clean post-readback does not repair cohort failure. BCH quote-expiry alert was already in the past and immediately fired; timing changes and stop race are excluded from this request. No Redis changes, native artifact rollback or vendor edits.

## Stage continuation and acceptance scope

Binance is the target platform. Stage5 must deliver **at least3 distinct passive levels on each permitted side**, with outward venue tick rounding, per-level reservation and aggregate full-scope risk admission; existing local two-level component evidence is insufficient. Multiple levels do not guarantee protection from extreme moves. Stage7 high-frequency command/ACK measurement and bounded retention are required deliverables. Both remain pending real canonical integration and venue evidence.

The current user boundary excludes caller timing/wire/stop-race changes; full Stage2/3/4/6 callback integration needs changes in these protected seams, so this slice delivers configuration and real entry events, without claiming those Stage callers complete. Existing uncommitted driver, readback, batch helper, economics helper and close Rust work remain separate and untouched. Funding native API remains a distinct Stage6 blocker. Production DEFERRED; continuous NOT_EXERCISED.
