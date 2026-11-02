# S1 active parser process / source delta

Native provenance test proc_1dda30c11496 (PID239196, rustc239874) still compiles original frozen source cafa762ae52cb830a92436fff293e91324536620. Do not duplicate test compilation. The compile was already reading its inputs before the following source change, therefore its eventual result must not be attributed to these newer receipt-limit lines.

New uncommitted, tested helper receipt limits: futures/income_query_contract.rs adds publication_limits; std-only actualmodule RED missingmethod→GREEN3tests. futures/execution.rs uses those original cut bounds in protection_income instead of always31/30000. Native typecheck for this delta pending after current compile. No wheel build/installation.

Python full suite prior result18failed/1469passed/42skipped/284subtests retained. Seven target harness failures repaired and37focusedpassed; eleven old-loaded API failures await B1. Parent source current f4f0a36 plus later evidence; runtime source unchanged by receipt limit correction. S1 still before SOURCE_LOCAL_ACCEPTED.
