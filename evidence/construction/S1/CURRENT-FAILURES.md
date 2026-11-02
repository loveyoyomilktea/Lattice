# S1 current failures after full suite

Full suite on old installed native: 18failed/1469passed/42skipped/284subtests, exit1. Eleven failures explicitly missing new clock/checkpoint APIs require B1 install. Seven target caller harness failures exposed new closure dependency; source guard no longer references unrelated read-only closure variable, isolated target-only fixture now binds original restore guard with an explicitly preconfirmed local state (not backend proof). Focused37tests passed after repair. No all-suite PASS claim.

Native provenance GREEN compile proc_1dda30c11496/PID239196 remains running, no duplicate. Current native source frozen at cafa762ae52cb830a92436fff293e91324536620 for that compile. New account source behavior must actually pass before closure.

Current parent HEAD9da871b78a3fea7c67ef7ce0dffc24f4ca435b60; no dirty source at this checkpoint. Source status remains before SOURCE_LOCAL_ACCEPTED for S1. B1/B2 not built/installed, permissions remain closed.
