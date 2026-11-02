# Step 5 non-native prebuild diagnostic follow-up

## Classification and retirement (not PASS)

Parsed all **82** exact `FAILED` nodeids from `runtime/evidence/rebuild/prebuild-python-diagnostic.log` (original result: 82 failed, 448 passed). The manifest includes the complete per-file distribution.

- Retired 3 stale legacy CLI/config test files, **11 definitions / 14 exact collected cases**: calibration script-directory import (1), old sandbox session sink configuration (1), old readback CLI (12, including four signed-proof faults). `app/lattice_live.py` stays deleted; no old runner or removed runtime schema restored.
- Archived original committed sources using `git archive` from revision `7817ad88d657bc8e12d3127638b261c3cc3b9a49` into `STEP5_NON_NATIVE_RETIRED_TESTS.tar`. Per-file archive/worktree equality, hashes, reasons and explicit parameterized nodeids are in `STEP5_DELETE_MANIFEST.json`. This records a retirement, not a successful regression.
- Fixed the one original hot CLI failure: no `leverage=None` payload, manual `--leverage` option, `set_leverage` action, or sender leverage parameter remains. Native fixed leverage remains the existing native adapter's `10.min(tier.initial_leverage)` policy, never Python/manual input. Pause/resume, add quantities, operation ID and expected membership version preserved.
- Remaining **67 original diagnostic failures are out of this child's scope**, not automatically all native blockers: includes missing dotenv (runner/skeleton) and current membership composition failures as well as missing built native exports/owner API. Parent must classify/fix/rebuild separately. No claim that removing 14 cases fixes these 67.

## Readback coverage boundary / parent action required

Existing new-path coverage remains `tests/rebuild/test_universe_controller.py::test_original_prepared_and_fresh_query_activate_then_checkpoint` (parameterized real controller gate), prepared-receipt corruption tests, native retirement-scope coverage and native owner source contracts. These are **not equivalent** to the retired terminal signed readback comparison tests.

No dedicated `tests/rebuild/*readback*` test file or canonical strict raw readback scope validator was found. Parent must transfer essential protections into the canonical controller and add new-path tests: reject duplicate/invalid/empty/whitespace/trailing-comma/native-ID scopes; preserve order and input config; filter symbol maps without fabricated quantities; refuse unresolved native instruments before execution; reject omitted, unsigned, stale and nonzero terminal proofs with exact per-symbol coverage, including targets outside the configured set. This child deliberately did not modify parent-owned controller/run.py or restore the old CLI. Until implemented and exercised, terminal readback equivalence remains **UNPROVEN**, not PASS.

## Executed checks

- RED hot CLI regression plus new manual-input rejection checks: **4 failed, 1 passed** for intended missing behavior.
- GREEN using `PYTHONPATH=target/release:. .venv-nt-wheel/bin/python -m pytest tests/test_runtime_hot_membership_command.py tests/test_runtime_universe_command.py tests/test_runtime_status_client.py tests/rebuild/test_native_leverage_owner_source.py tests/rebuild/test_universe_controller.py -q`: **35 passed in 0.32s**. This uses local existing artifacts; source/native-controller gates are not a new native build claim.
- Remaining-suite collection using same environment: **522 tests collected in 0.35s**, exit 0. Collection is not execution. Concurrent parent/other-agent edits may change the total later.

No build, network call, commit, vendor modification or native test modification performed.
