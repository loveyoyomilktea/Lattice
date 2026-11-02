# Funding custom-route review — required before artifact promotion

Review deleg_cf954a2a established scalar CustomData response supported and dispatched to on_historical_data; parent added wrapper unwrapping. Not runtime evidence.

Required fixes before new NT wheel:
1. environment Debug `Live` must become canonical `LIVE` (exhaustive enum/serde).
2. Page ts_request must preserve original RequestCustomData.ts_init, not later HTTP start; preserve http-start separately if needed.
3. Payload loses envelope client ID; embed client identity or bind original request ID to immutable configured provenance in caller, never infer account from product/instrument.
4. Generic from_dict/from_json deserialize bypassing constructor validation. Shared validation must cover exact row fields, bounds, query-ms equivalence, canonical labels across all ingress.

Current native test process proc_dfc5eee44778 is compiling a frozen source snapshot; do not edit underneath rustc. Its result is limited to weight RED/custom source compilation and will not prove these pending fixes. Preserve original failed logs. No venue access or order gate opening.
