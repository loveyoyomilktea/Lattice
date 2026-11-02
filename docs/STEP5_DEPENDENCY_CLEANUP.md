# Step 5 Python dependency cleanup

## Outcome

- `app/bounded_event_sink.py` and `app/continuous_references.py` moved byte-for-byte to `runtime_support/`; SHA-256 assertions checked against the pre-move worktree bytes. Neither contains imports of another app module, so no relative import adjustment was necessary.
- Removed 22 other app Python files. No changes here to crates, config, vendor, RuntimeUniverse core, strategies, run.py, or tools. Canonical strategy imports were already changed by the parent.
- `STEP5_APP_REFERENCE_INVENTORY.json` records AST imports and textual references before deletion. Historical `.evidence-local` and `runtime` scripts remain historical evidence, not current canonical launchers. Current tools/strategies/bridge/quotes/runtime_support/tests have no app references except the deliberate negative boundary test.
- `STEP5_DELETE_MANIFEST.json` records exact worktree-byte hashes, sizes, reasons, moved destinations, retired definitions and retained test files. Retired 262 old-owner/transitive-fixture test files (1,053 test definitions); additionally removed the old sizing test class while retaining its pure extension-loading fixture for SIM tests, and one retired sink-argument-adapter test from the otherwise retained real writer suite. These are retirements, NOT passing regressions.

## Test identity limitations

The second-stage native-owner retirements have actual collected nodeids from `STEP5_PRE_RETIREMENT_NODEIDS.json`. First-stage legacy app retirements have AST base identities recovered from HEAD, explicitly marked as such, NOT exact parameterized collected nodeids. Seven previously untracked retired test files have hashes/definition counts but no recoverable full nodeid list. This limitation is explicit in the manifest; the parent must not represent these as a complete pre-retirement collected inventory.

## Native protection retained

All standalone NT acceptance scripts (including Cache generation, close mapping, funding, financing) remain. Native HTTP transport, exchange-time, membership and persistence contracts remain. Added `tests/test_native_checkpoint_owner_retained.py` to exercise real original Cache rejection without a database and the new controller's exact Cache identity/no-backend gate; no fake Cache, no Redis durability claim. Old cleanup tests that extracted methods from the deleted app owner were retired rather than preserving the old algorithms. RuntimeUniverse native tests remain.

## Executed verification

- RED: boundary suite before move: 1 failed (`sink still owned by legacy app`), 1 passed.
- GREEN: bounded writer/reference suites plus boundary: **114 passed, 32 subtests passed** using `.venv/bin/python`.
- Original NT wheel plus existing lattice artifact: checkpoint-owner, Cache generation, boundary, bounded sink, retained SIM attribution and markout: **31 passed, 20 subtests passed** using `PYTHONPATH=target/release:. .venv-nt-wheel/bin/python`.
- Final remaining-suite collection with original wheel and existing extension: exit 0. No native build or network operation.
- A separately run observability subset had one failure in the parent-owned implementation (`PENDING` string versus expected structured missing-Cache diagnostic); other 10 tests passed. Parent must rerun after its concurrent fix.

No full-regression success claimed. Parent must independently recheck all references and run the final frozen suite. A plain `.venv` collection lacks NT, lattice and jsonschema dependencies; use the original NT wheel environment above.
