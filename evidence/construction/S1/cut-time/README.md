# S1 cut-time contract evidence

Scope: crates/lattice-py/src/protection_owner.rs and tests/test_protection_restore_v2.py.

- 01-debug-interface-red.txt: actual original target/debug/liblattice_py.so lacks observe_reported_income_equity_v3; two failing tests before implementation.
- 02-debug-build.txt / 03-delayed-cut-green.txt: original source debug extension built offline; delayed cut and replay pass with account watermarks at cut time.
- 04-contract-red.txt: actual debug extension accepted cut > processing upper before validation was implemented, producing assertion failures.
- 05-debug-build.txt / 06-contract-green.txt: processing/day validation implemented; V3 passes, full regression exposed a pre-existing Python restore helper KeyError when identity was removed.
- 07-regression-green.txt: fixed test helper to allow malformed state to reach native restore; all 25 tests pass, including old V2, midnight day binding, halt/restore/replay and bounded continuation.

Commands (repository root):

```
PYO3_PYTHON=$PWD/.venv-py312/bin/python cargo build --offline -p lattice-py
LATTICE_PROTECTION_EXTENSION_PATH=$PWD/target/debug/liblattice_py.so LATTICE_REQUIRE_PROTECTION_V2=1 .venv-py312/bin/python -m unittest discover -s tests -p test_protection_restore_v2.py -v
```

V3 inputs replace V2 now_ms with cut_time_ms, processing_lower_ms and processing_upper_ms; capacity remains optional. Native checks cut=end, cut<=processing_upper, processing_lower<=processing_upper, day_id=cut//86400000. It delegates to unchanged V2 using now_ms=cut_time_ms. Processing bounds never advance account or risk watermarks. Invalid timing halts an active owner at max(existing risk watermark, cut), preserving prior checkpoint/account cursor. Processing lower may be after cut (normal delayed delivery).

COMPONENT ONLY / NOT READY: native timing validation cannot establish that a reported equity value is an actual account equity snapshot at the cut. Caller must independently prove that relationship. Income completeness assertions, receipt strings and dictionaries are not proof. Existing false owner-persistence coverage remains false. No production caller migration is claimed.

No release build/copy, commit, or network operation was performed. Parent owns final build. Existing unrelated untracked evidence/construction/S2/sim/generated-sim-Cargo.lock was left untouched.
