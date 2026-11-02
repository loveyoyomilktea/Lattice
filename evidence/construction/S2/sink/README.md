# S2 OBSERVATION_QUEUE_V1 local sink

Scope: local Python source and real tempfile/worker tests only. Production activation, venue behavior, canonical caller integration, and recovery acceptance are NOT established. Parent remains sole writer of app/lattice_live.py. No network/cargo/commit or system startup performed.

## Exact API

```python
from app.bounded_event_sink import BoundedEventSink
sink = BoundedEventSink(existing_observation_path, capacity=caller_explicit_capacity,
                        writer=None, max_event_bytes=65536)
sink.start()                                      # explicit, single-use
accepted = sink.enqueue(kind, payload, symbol=None) # symbol is keyword-only
status = sink.snapshot()
failed = sink.fail_closed                         # read-only sticky bool
error = sink.worker_error                         # original exception or None
joined = sink.stop(timeout=caller_finite_seconds)  # timeout keyword-only
```

`enqueue(..., symbol=...)`: payload must be a JSON-safe dict. Nested containers detach before return. True means memory acceptance, never backend or durability confirmation. Only kind `quote` is diagnostic: pending same-symbol quotes may replace earlier quotes and accumulate coalesced_count. All other kinds (including fill/risk) are critical, remain FIFO, and never coalesce. Full queue returns False; critical rejection latches fail_closed. Invalid/oversized/credential-key payload raises a sanitized ValueError and latches fail_closed for critical kinds. Capacity counts pending records; at most one additional record is in flight. Serialization costs bounded caller input; enqueue never waits for queue capacity and performs no file I/O. A short in-memory mutex serializes queue changes, so this is not a hard real-time/lock-free guarantee.

`writer` optionally transfers sole ownership of an existing local append adapter implementing append(bytes)->None (complete row or raise) and close()->None. Worker calls close once; stop-before-start closes a supplied adapter once in caller context, so such adapters must have bounded close behavior. Default writer opens the existing observation path with O_APPEND|O_CREAT and mode 0600 for newly created files, preserves existing bytes, and performs one os.write per JSONL row. Short writes fail closed and are not retried because persistence may be ambiguous. This is local atomic append operation semantics, not a multi-process regular-file atomicity or fsync/crash-durability claim. Parent guarantees single ownership of the original observation file; do not introduce a trade ledger.

`stop` stops admission and requests draining. True means real worker joined (including a failed worker); it does not mean all events persisted. False means live worker remains blocked past timeout, latches fail_closed, and leaves writer ownership with that worker; release underlying I/O then call stop again. Python cannot safely kill a stuck writer. No restart or latch reset is supported.

`worker_error` exposes failure to trusted parent logic, without printing exception text. `snapshot` contains no payload, path, traceback, or exception message. It returns contract/capacity/pending/inflight/accepted/written/coalesced/critical_rejected/diagnostic_rejected/invalid_rejected/write_failed/fail_closed/stopping/closed/worker_alive/worker_error_type/close_error_type. closed records close-once claim, not successful close confirmation; check close_error_type. Accepted quote count includes coalesced calls; actual rows written exclude replaced quotes. Failed in-flight write is counted; unprocessed pending records remain visible after failure.

## Parent integration hooks

1. Parent constructs exactly one sink for its original local observation file, with explicit configured capacity, then explicitly starts it during authorized lifecycle setup. No module import or constructor activates the system.
2. Native fill/risk callback passes only projected credential-free JSON values, preserves original native evidence identity, and checks enqueue's bool. On False or sanitized ValueError for critical events, parent immediately invokes its existing fail-closed permission withdrawal path. Sink never changes trading/risk authority itself.
3. Parent polls snapshot/fail_closed on its independent control timer. This is mandatory: worker may fail after the last successful enqueue without any subsequent callback. Withdraw authority when fail_closed is true or worker_error exists. Do not log original error message/traceback blindly.
4. Parent calls stop with its finite shutdown deadline, checks joined, worker_error, pending/inflight/write_failed, and written accounting. A blocked/live or failed worker is an explicit unresolved observation/recovery condition, never a successful backend receipt.
5. Never pass secrets or credentials, including in free-form values: recursive credential-key rejection is only defense in depth, not a general sanitizer. Parent projects allowlisted observation fields before enqueue.

## Execution evidence

02-critical-red.log proves missing implementation assertion failure; 03-critical-green.log proves blocked real writer/critical capacity passed. 04/05 quote and 06/07 lifecycle and 08/09 boundary logs retain real RED/GREEN output and child process exit codes. 01 records unavailable pytest (no install/network attempted). All focused tests use unittest and real temporary files/threads, not mocked sink state. Final 11-focused-final.log: 11 tests, zero failures/skips, warnings treated as errors.

10-regression.log is an actual attempted full repository unittest discovery using .venv/bin/python. Exit -11 (SIGSEGV), with preceding import errors and native-unavailable skips. It has no completed aggregate counts; no full regression pass is claimed. Sink tests in that run passed before unrelated discovery/native failures. Broader integration validation remains parent-owned.
