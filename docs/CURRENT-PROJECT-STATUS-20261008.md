# Lattice Current Project Status

evidence_class=CURRENT_PROJECT_STATUS
source_revision=331d9357f305372c9fddc3909146620a58c72eba
worktree_revision=final_closeout_head
runtime_verified=true
superseded_by=none

## Project Boundary

This is the current project-level status summary for the task-0 closeout boundary. It is not a Testnet or Production receipt and does not open the order gate.

- Current code baseline before project-level closeout: `331d9357f305372c9fddc3909146620a58c72eba`.
- Closeout commits after that baseline are documentation/provenance and test-history changes only; no Lattice business code was changed.
- Current full Python tests at the task-0 baseline: `174 passed`.
- Order gate: `CLOSED`.
- Production readiness: `NOT_READY`.

## NT Vendor

- Vendor path: `vendor/nautilus-trader/`.
- Vendor status: clean and pinned to `9a34c92e8db532a0f463a76c0d65580ea8a4881a`.
- The prior dirty NT source changes were not accepted as a vendor revision.
- The unaccepted source draft is preserved at:
  - `docs/nt-vendor-draft/nautilus-trader-9a34c92e-dirty.patch`
  - `docs/nt-vendor-draft/PROVENANCE.json`
- Draft status: `NT_SOURCE_PATCH_DRAFT / COVERAGE_UNPROVEN / NOT_LOADED / NOT_CANONICAL_EVIDENCE`.
- `coverage_complete=false` remains unresolved. The draft has no wheel build/install/import proof and is not a dependency of task 1.

## Task 0

Task 0 independent removable consumers are complete and separately committed:

- `expected_outcome` removed.
- `observation_mode` removed.
- `hold_after_flatten_secs` removed.

The remaining six fields are suspended with ownership already decided:

- `entry_side`: task 1 or task 12.
- `reconnect_after_position`: task 1.
- `entry_timeout_secs`: task 3 plus task 1 order-state ownership.
- `flatten_timeout_secs`: task 3 plus task 1 order-state ownership.
- lifecycle `max_runtime_secs`: supervisor.
- `cycles`: supervisor.

No supervisor or replacement lifecycle state machine was created in task 0.

## Known Blocker

The canonical order runner was exercised with the project Testnet config. It reaches NT strategy `Starting/on_start`, then exits with:

`TypeError: Clock.set_timer() got an unexpected keyword argument 'interval_ns'`

This blocker belongs to task 3. The run submitted zero orders. It is not a lifecycle PASS and does not authorize Testnet or Production.

## Evidence Boundaries

- Historical plans and audits are archived with `evidence_class=HISTORICAL_ONLY` and explicit source/worktree revision fields.
- Historical documents do not prove current-head runtime behavior.
- The NT vendor patch draft does not prove loaded wheel capability, reconciliation completion, coverage, remote zero state, or canonical caller wiring.
- Local tests do not promote Local evidence to Testnet or Production.

## Next Step

Next task: task 1, after this project-level closeout is accepted. Do not treat the NT patch draft as an implicit task-1 dependency. Do not repair the Clock bug in task 0.
