# S1 live process ownership

As of this checkpoint:
- Native actual parser GREEN/regression: proc_1dda30c11496 PID239196, log nt-raw-provenance/parent-green-regression.log. Original target, one cargo writer. It reached nautilus-binance; no duplicate compile.
- Python current-source suite with OLD installed native: proc_4d7094b39de9 PID239471, log python-current-suite.log. This run includes required-new-interface failures (e.g. clock missing) as real failures; do not treat exit0/skip of unrelated tests as installed-new-native validation.

Parent source clean at ccdba4f before these read-only test runs. Most recent native head cafa762ae52cb830a92436fff293e91324536620. B1/B2 packages not built, no installation, Q0 unchanged.

Next source defect already noticed, not edited during frozen native compile: income publication max_requests/max_elapsed_ms are still hardcoded31/30000 even when explicit QueryAccount bound differs. Fix receipt producer fields from original income_cut after current test finishes; exact serialized-Params validation/correlation tests also pending. This is regular S1 producer/consumer work, not acceptance or authority to send risk.
