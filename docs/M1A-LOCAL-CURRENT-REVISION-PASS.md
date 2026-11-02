# M1a local current revision acceptance

Status: `M1A_LOCAL_CURRENT_REVISION_PASS`.

This is the explicitly authorized local acceptance boundary. It does not close live financing/order lifecycle evidence, clear provider quarantine, or authorize M1b/M1d/M2–M8. Production remains NOT_READY, trading_enabled=false, clearance=NOT_GRANTED, network_requests_permitted=false. Historical remote state remains UNKNOWN.

Exercised parent revision: `3a4741d9cdb163584a38be89ff73728f446476c9`.
Vendor revision: `6c913ef07430376acf2f78512e6ea95b22b4e525`.

## Repairs and transport evidence

- Proven-unsent signed/batch credential errors and batch serialization execute before durable pending or budget debit. RED reproduced three pending leaks; GREEN proves no marker and subsequent actual HTTP request succeeds.
- Legacy base cooldown/418/manual/probe/pending/corrupt states cause zero sends. Existing historical hash and later scope rotation require offline migration. One base binds one scope; this is not a host-wide egress sharing claim.
- Real loopback 429/418 responses with persistence-lock failure latch locally and retain durable pending to block reconstructed peers.
- Held old success response excludes peer send until response commit; new probe remains protected.
- Exhausted ordinary budget causes zero ordinary sends while account and terminal recovery requests each send once.
- Actual native provider key `binance:global` is consumed; provider quota unavailable causes zero sends and pending release.
- Cross-process libtest name derives from module_path; parent requires `running 1 test` and child acknowledgment after the pending assertion. Both standalone and crate test layouts execute the child, preventing zero-test false PASS.

Final native HTTP result: 126 passed, 0 failed, independent process exit0. Native Cache/PyCache baseline JSON/event/ingress behavior: 2 passed; unproven delta remains NOT_READY_DELTA_UNPROVEN.

## Loaded artifact

Complete wheel: `runtime/nt-source-p9/dist-m1a-local-pass-complete/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl`.
SHA256: `7d2932bf73ad1b3a6d98e4327ab918595817b785fff2fbd09d5a2cd6cbd80129`.

Actual imported extension: `.venv-nt-wheel/lib/python3.12/site-packages/nautilus_trader/_libnautilus.cpython-312-x86_64-linux-gnu.so`.
SHA256: `1122b58739a9441372edf2471bf31d28e17dc398f3eda57776857d9456ab3f26`.

One native build completed in119m17s. Source freeze15 hashes unchanged. Original background process handle was lost after signal1; the original OS build continued and final cargo/maturin successful completion and complete archive were read back. Original exit code is not invented or reconstructed. Packaging/install exited0; wheel native hash equals actual imported native hash; PyInit__libnautilus exists.

Installed native via existing Python Binance API: loopback429 hits1, persisted cooldown, same-scope blocked, changed-scope blocked, known-response pending0, exit0. Cache API is callable; absent baseline rejects. Installed full caller suite:1349 passed,241 subtests,exit0.

Original defective wheel SHA256 `a6ef4913f75074e842931f58eaeab44e94ea4fc78c8094c33d2f11e24b88c83b` and prior receipts/logs remain unchanged.

Formal receipt: `evidence/M1A-Local-Current-Revision.json`. Exact log hashes and limitations are recorded there. Logs are stored under `/root/lattice-m1a-http-final4.log`, `/root/lattice-m1a-loaded-http.log`, `/root/lattice-m1a-installed-full.log`, `/root/lattice-m1a-cache-behavior2.log`, `/root/lattice-m1a-local-pass-wheel.log`.
