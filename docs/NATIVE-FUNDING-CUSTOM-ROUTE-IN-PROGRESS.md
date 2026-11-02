# Native funding custom route — implementation in progress

Authority: user Production authorization, docs/PRODUCTION-IMPLEMENTATION-AUTHORITY.md. No venue request/orders performed.

Direction completed-price source/binding/canonical explicit observer implemented90e0d16. Official Rust282 passed; loaded Python1333/266 subtests. Lattice hash0252dc48fe19cd48da45366fbe06fbf8bc686b4dc40628fbde0720ef52a7ed94, alias atomically installed. Does NOT prove bar subscription/volatility producer/automatic target; explicit params remain mandatory, no proposal auto-approved.

Native funding source expanded through existing DataActor.request_data→DataEngine→BinanceFuturesDataClient.request_data→self.http_client.clone().query_income_history. Typed row/page retain request ID/instrument/bounds/limit/product/environment/original query/receive times, exact income/tranId/time, duplicate rows and UNPROVEN coverage. No new HTTP client for this route. Python exports updated from same wrapper source. Independent review pending. Original loader remains loaded but public runtime action disabled until safety gate closes.

Test/build state:
- First income-weight RED compilation hit contemporaneous missing-type TDD RED in data_types; not a cost assertion. /root/lattice-income-weight-red.log preserved.
- Frozen-source native lib test proc_dfc5eee44778 running /root/lattice-income-weight-red2.log; no terminal result yet. Added weight test expects30, existing request_costs still1, implementation intentionally NOT changed before actual assertion RED.
- Official Binance docs account page current IP weight30 for GET /fapi/v1/income (https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account), not guessed or order-count budget.
- Typed custom loaded acceptance currently RED missing class on installed old NT wheel: tests/funding_custom_loaded_acceptance.py. No new NT wheel installed or claimed loaded.
- Parent canonical consumer unknown request rejects; new on_historical_data unwraps CustomData.data on actual NT callback shape. Positive typed-page caller acceptance awaits loaded wheel.

Blocking safety: income endpoint verified weight; shared host/quarantine enforcement still absent/not proven. Full account financing provenance and flow coverage remain unresolved; do not enable Production order gate simply because user authorized execution. Preserve risk limits/trading_enabledfalse until dependency closure.
