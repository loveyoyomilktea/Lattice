# Config environment repair and bounded connectivity verification

Result: LOCAL_CONFIG_PASS / REDIS_AUTH_PASS / BLOCKED_REMOTE_AUTH. No orders submitted or authorized by this verification. Testnet readiness remains blocked; no LTC remote-clean claim.

## Changes

load_config resolves ${VAR_NAME} recursively before validation/client construction. Process environment takes precedence (including an empty value, which fails); project-root .env supplies fallback values. No shell execution, no global environment mutation, no secret logging. Missing/empty/unresolved references and malformed assignments fail closed. .env accepts literal KEY=value, optional export, quoted values and comments; no shell substitution, nested interpolation, escapes or multiline values. Errors include names/line numbers only.

New module app/config_environment.py; new tests/test_config_environment.py. Two existing quote-parser tests use inline synthetic credentials/password instead of requiring private credentials. Pre-existing dirty source/test changes are excluded from this commit.

Private config/testnet.json changed only Redis reference from ${LATTICE_REDIS_PASSWORD} to ${REDIS_PASSWORD}, matching the existing project .env variable. No .env contents changed. .env and both formal configs remain ignored; the private config edit is not committed. Both .env and testnet config permissions verified 0600. API key/secret and Redis password resolve to nonempty values; presence does not validate venue account identity or permissions.

## Actual validation

RED: new environment expansion test failed with unresolved placeholder. GREEN: new tests plus quote parser tests and loaded signal/portfolio tests: 16 passed in 0.94s.

Redis: load_config PASS; RESP AUTH +OK; PING +PONG through configured host/port and resolved password. This proves Redis authentication/connectivity only; NT persisted-order/nonzero-position recovery was not verified here.

Canonical NT command: .venv-nt-wheel/bin/python app/lattice_live.py --config config/testnet.json --run-data-only --verify-native-readback. One bounded invocation, no orders. Logs redacted before storage under runtime/config-env-verification/nt.stdout.log and nt.stderr.log; process.json records runner exit 1 (outer log-capture script exit 0 is not runner success). At 2026-10-11T12:08:11.424944255Z NT execution client failed signed hedge-mode query: Binance -2015 Invalid API-key, IP, or permissions for action. Receipt FAIL_CLOSED_NATIVE_READBACK_CAPABILITY. Node reached Event loop stopped and Disposed. No retry or order phase. Public metadata retrieval is not successful signed authentication. Receipt network_started=false does not erase the logged actual signed request attempt.

Broader scoped regression: 154 passed, 26 failed in 8.29s. Remaining tests depend on removed BTC per-symbol overrides, mismatched configured scope and standalone quote_calibration import behavior; full suite PASS is not claimed. Earlier filtered run also observed a quote-expiry timer race (3 failed/150 passed/24 deselected); later broad run did not reproduce that timer failure. None of these caller/timer issues were modified. compileall and git diff --check passed.

## VPIN diagnosis and uncalibrated recommendations

Source: vendor/market-maker-rs/src/analytics/vpin.rs:345-414. Input is trade.size in base units. Each trade completes at most one bucket; oversized trades are not split across buckets. Once completed_buckets reaches num_buckets, readiness persists as a rolling window; small bucket volume does not repeatedly reset warmup. Current bucket_volume=1/num_buckets=20 needs 20 completed buckets, not merely 20 seconds. Base-unit volume 1 means radically different notional/time horizons across ten symbols. Low Testnet trades, insufficient complete buckets, startup/new signal state or unclassified trades are diagnostics to inspect; historical warmup cannot be attributed to frequent small buckets alone.

Loaded real lattice_py local probe with current parameters: 19 size-1 BUY trades -> VPIN warmup; 20/21/40 -> READY. This is local, not live-flow evidence.

Source: crates/lattice-adapter/src/live_signals.rs:292-295: widening=min(VPIN * vpin_bps_per_unit, max_vpin_widening_bps), applied on each side with tick rounding. Current 1/1 permits 0..1 bps per side. Increasing cap alone with scale=1 cannot increase the maximum; a small change may be masked by ticks. Toxicity threshold 0.7 is passed to native config but widening uses VPIN continuously, not a threshold switch.

Tonight's conservative uncalibrated baseline: retain bucket_volume=1, num_buckets=20, threshold=0.7 pending observed per-symbol trade volume; do not enlarge volume to solve warmup. Suggested separately authorized impact experiment: vpin_bps_per_unit=2 and max_vpin_widening_bps=2 (0..2 bps per side), explicitly UNCALIBRATED, measured before/after tick rounding. Prefer future per-symbol volume chosen from observed trade flow so a bucket represents about 2-5 seconds; with 20 buckets the target window is about 40-100 seconds. Current shared config cannot express per-symbol bucket sizes; no new wire or schema introduced. Increasing signal widening can reduce fills, so it is not a fix for tonight's authentication or fill blocker. No signal parameters changed.

## Other configuration decisions

trading_enabled remains false. Set true in the sole formal config only immediately before a bounded order-enabled invocation after valid fresh signed readback, exact scope/venue admission, resolved incident residuals and successful auth. Current -2015 forbids opening the gate.

max_runtime_secs remains 30. In current app/lattice_live.py the field is consumed by data-only paths (1657/1917/1970), but run_order_lifecycle calls node.run directly and does not consume it. Non-order parser accepts 1..120. Thus changing to 180-300 does not extend order lifetime and would break readonly parsing. A 240-second observation budget is a reasonable explicitly uncalibrated suggestion once canonical bounded supervision/stop is verified; no caller or stop logic changed here. Runtime length is not quote price validity or order residence.

Portfolio: gross/net/delta use account equity; per-symbol bound is RiskParity allocated capital multiplied by 0.1, not simply equity*0.1 (live_portfolio.rs:93-131). Equal allocation across 10 symbols gives 1% of equity per symbol. Current delta0.1/gross0.2/net0.1 are conservative but not inherently invalid. Unknown real equity, volatility allocation, pending reservations and venue minima prevent a grounded relaxation. Keep current values tonight; record actual native scaled/reject reason and headroom before changes. Illustrative fallback only, UNCALIBRATED: delta0.5, symbol0.2, gross1.0, net0.5 increases risk substantially and is not applied or required for launch. Input unavailable/warmup is not proof of hard-risk rejection.

HedgeCalculator: Rust live_portfolio.rs:279-312 is wired to generate suggestions when observed correlations and nonzero exposure exist; Python native admission caller at app/lattice_live.py:3281 records decision but does not execute suggestions as hedge orders. true does not itself establish automatic hedging. Local loaded native probe with two correlated assets, true and nonzero exposure returned admitted and hedge_suggestions successfully. Live auth failure leaves Testnet branch unexercised. Keep true as current explicit config; false is appropriate if the desired policy is no diagnostic hedge suggestions, but not needed to fix auth. No flag changed.

Quote: app/lattice_live.py:2500-2511 copies global parameters then applies select_quote_override for every symbol before LiveGlftQuote construction. Per-symbol gamma/kappa supersede global risk_aversion/order_intensity for this canonical order path. Current gamma0.5 equals global0.5; per-symbol kappa1999.7500104166666558159722383690889297969757959051 supersedes global1.5. Globals remain required fallback/shared research contract, not a second quote owner; do not delete without migrating all consumers. TARGET_SPREAD_INITIAL_UNCALIBRATED provenance retained; no gamma/kappa edit.

## Remaining blocker

User must verify the project .env Testnet key/secret pairing, Futures Testnet source/account, API permissions and IP allowlist out of band. No credential value belongs in chat. Binance -2015 cannot distinguish these causes on its own. After correction, a fresh authorized single canonical signed readback is needed; this report does not authorize blind retries or claim real orders/fills.
