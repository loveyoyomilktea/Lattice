# RuntimeUniverse preload pause/resume — local evidence

Base revision: `142d7e4d6eb211cd19d77a8d4b77c33f28ae0834`.

## Implementation

One Rust-owned PyO3 `RuntimeUniverse` is created from all configured symbols before the canonical LiveNode and assigned to its existing `BoundedOrderLifecycleStrategy`. Configured scope remains unchanged. Pause denies entry, withdraws the target's existing level-zero maker desired quotes, and calls the existing owned cancellation/residual flatten path. Quotes and native readback continue; paused contexts do not finish or trigger global terminal shutdown. Global native stop retains its existing completion path.

Portfolio allocation rows and new quote admission use the same active symbols. Paused native account exposure is queried before every new entry admission and final submit; any paused open orders, inflight orders or positions conservatively block other entries until clean. No budget model or Rust adapter changes.

Resume requests fresh native status, position-risk and exchangeInfo catalogue through existing NT Binance loaders, and a fresh native PRE_ENTRY generation. The existing comparator validates exact full configured provenance and target-only clean state. Instrument rules must match fresh exchangeInfo and native Cache; changed rules request native instrument refresh and leave the symbol paused for explicit retry. Timeout is ten seconds; another pause cancels pending resume, and global stop refuses commands. Successful resume retains the node, clears the target's prior order observations, and advances only its cycle. The global opening preflight fields are unchanged.

## Operator command

The order-enabled canonical strategy prints `runtime_universe_socket` on start. Linux Unix datagrams use SO_PASSCRED, same-UID validation and a 0600 socket in an owner-writable directory. Commands are processed by the existing 100ms native readback callback; no extra runner, execution client or order path.

```
.venv-nt-wheel/bin/python tools/runtime_universe_command.py --socket runtime/universe-<PID>.sock pause BTCUSDT
.venv-nt-wheel/bin/python tools/runtime_universe_command.py --socket runtime/universe-<PID>.sock resume BTCUSDT
```

A resume acknowledgment with `permit: Paused, resume_pending: true` acknowledges the refresh request, not completed resume. Completion is recorded as `runtime_universe_resumed`; repeated resume after completion returns an error because the symbol is already Active. Socket collisions fail closed and are never automatically unlinked. Normal caller finalization closes the socket and cancels pending tasks. Read-only verification does not open a control socket.

The old `runtime_universe_control` export remains a receipt-only compatibility probe and is not a persistent runtime command owner.

## Verification

- RED observed: missing Rust resume method, missing PyO3 class, missing canonical owner, missing external command transport, missing resume integration, missing allocation gate, final submit accepted paused entry, pending resume not canceled, timeout retained pending task, missing operator sender.
- `cargo test -p lattice-runtime`: 14 passed.
- Release build: `PYO3_PYTHON=.venv-nt-wheel/bin/python cargo build -p lattice-py --release`; installed callable artifact copied to `target/release/lattice_py.so`.
- Artifact SHA256: `3e9d98a5dbc4012623a0460b8035f36cd61cf5b5ae9b48ad6f8b5695102dc645`.
- Focused canonical, universe, continuous-driver, autonomous-stop and environment suites: 232 passed in 22.64s.
- Final full Python suite: 487 passed, 47 subtests passed, four unrelated failures (two ops credential environment fixtures, zero-position credential environment fixture, release baseline forbidden tracked payload expectation), completed in 39.75s. A parent full-suite run reported SIGSEGV in native offline strategy construction; the writer's final full rerun and focused run completed normally. Root cause of that separate crash is unresolved.
- `git diff --check`: clean.

Local tests use the exact nested canonical strategy registered with real NT LiveNode objects. Reduction tests use real native Position and Order objects with read-only Cache views and captured submission/cancel boundaries: actual residual 0.007 -> 0.004 -> closed. Signed preflight receipts and metadata used by the successful resume test are explicitly local fixtures; no HTTP or venue observation is claimed. Unix command tests exercise actual datagrams. No live orders, config changes, NT rebuild, vendor edits or adapter edits were performed by this task. Existing launch blockers remain.

## Historical boundary

Parent audit found first Rust universe in `b0b2bd1` (2026-10-01), initially Active/Draining. Paused appeared in `bdef69d` (2026-10-03), but the control export recreated the universe each call. Retained old Python transcripts describe a shared per-strategy universe and preloaded subscription registry. An older Rust/config-reload pause/resume shape was described as SELF_IMPLEMENTED/local-only in old HEAD `1cf8c4e`; its removed source and old `paused_symbols` reload are not restored. No historical canonical venue pause/reduce/resume proof was recovered. Current local implementation does not promote those reports to live execution evidence.
