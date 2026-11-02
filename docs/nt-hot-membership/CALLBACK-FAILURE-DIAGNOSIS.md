# Callback barrier historical failure diagnosis

Historical process `proc_dc95feff87ef` exited 101 because the owner deliberately dropped the FIFO marker during a behavioral mutation test. It was not established to be a cache or source-map defect.

Original delegation transcript: `/root/.hermes/cache/delegation/live/deleg_bdaf1dab/task-0.log`.
- 19:17:16: the test changed `DataEvent::CallbackBarrier(marker) => marker.complete()` to `DataEvent::CallbackBarrier(_marker) => {}`.
- The resulting run reported `receipt.is_consumed()` false, as required by the negative test.
- 19:18:14: owner completion restored.
- 19:18:39: transcript explicitly identifies the dropped-marker behavioral RED.
- Commit `b1749194896b7bb9ad63bcd6faa063a3e49d42cc` preserves owner completion and negative/positive focused tests.

The parent verified the mutation and restoration entries in the original transcript. Prior stale-cache attribution is withdrawn; historical failure output remains unchanged. This closes cause attribution for this specific intentional mutation. Current-revision suite rerun and actual Binance producer coverage remain distinct gates.

Current full live suite log `/tmp/lattice-live-suite-current.log`: 412 passed, 3 failed, exit 101. Callback barrier tests were not among these failures. Failures: logger global-install conflict, stop-refresh ERROR overwritten with STALE_SCOPE, newly added retirement entry-fence RED. This document is diagnosis evidence only, not Production validation or complete hot-membership PASS.
