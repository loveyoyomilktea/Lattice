# Tasks 18–19 observation scope

Latest user-defined numbering: task 17 small-scale Testnet, task 18 expanded Testnet, task 19 selected full-pool 24-hour observation. Historical reform-plan numbering is retained; this file records the explicit mapping rather than renumbering history.

User authorized changing only `config/testnet.json` symbols and `order.base_qty_per_symbol`. Credentials, quote parameters, runtime settings, risk settings, source, NT vendor and artifacts are unchanged. Private config is not committed.

The experiment pool is ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT, ADAUSDT, LINKUSDT, AVAXUSDT, LTCUSDT, DOTUSDT, BCHUSDT. This is a selected ten-symbol pool, not the complete venue universe. Native NT metadata established instrument precision and venue minimum quantities/notionals. A single public Testnet ticker snapshot supplied quantity-planning reference prices; it is not an execution or cleanup path. New quantities were rounded upward to native size increments at 125% of max(project 10 USDT, venue minimum notional). Existing ETH/SOL quantities were preserved. Canonical startup and submission admission remain authoritative for changing prices and caps.

Task 18 uses one four-symbol and one ten-symbol canonical observation, each with fresh signed read-only preflight and a 180-second SIGINT condition stop. Raw process exit/classifiers remain intact; no-fill is observation-only. Missing callbacks, routing errors, nonclean readback or source errors remain structural limitations.

Task 19 uses the same canonical CLI without `--terminate-on-lifecycle-terminal`, with one external SIGINT deadline of 86400 seconds and 20-second kill grace. There are no repeated entries, process restarts or alternate execution owners. The current canonical strategy marks each symbol terminal and skips later entry/quote processing for terminal contexts. Consequently this experiment can observe process/connection longevity but cannot prove continuous market making for 24 hours. The limitation is retained; no forbidden caller/timing repair is introduced.

A launched background process is RUNNING, not completed or accepted. Final task 19 evidence and its independent commit require actual completed process duration, attribution snapshots, raw receipt, terminal exact-scope readback and protected hashes. A short exit or failure remains PARTIAL. Production readiness remains DEFERRED.

Raw outputs: `runtime/task18-four/`, `runtime/task18-ten/`, `runtime/task19-soak/`. Receipt-only aggregation never owns orders. Task 18 result: `evidence/Task18-Testnet-Expansion.json`. Task 19 final result is written only after process completion: `evidence/Task19-Testnet-24h-Observation.json`.
