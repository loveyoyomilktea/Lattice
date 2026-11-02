# Parent-owned recovery verification

Authority: approved target-inventory delivery plan; user authorizes minimal necessary wires and continued implementation. Real trading remains gated separately.

Recovery base HEAD: 53139b45c545a4293d137e566a80d9eecbcd6a45. Parent follow-up commits: 12fafdd (observed transition/canonical identity and membership gates), e0efdfb (funding symbol conflicts).

Executed by parent in this recovery:
- release lattice-py build exit0; atomic alias installation.
- artifact target/release/lattice_py.so SHA256 10fff13c34d64ad4f7e7c8963601176473e7d42363dce0d1012071ef6721fd1f.
- target/funding/close snapshot/caller focused: 100 passed.
- observed identity/inflight-close regression: RED4 failures then GREEN12 passed with caller suite.
- complete Python suite: 1109 passed,266 subtests; /tmp/lattice-resumed-full-python.log.
- lattice-adapter/runtime/py release tests:272 passed across48 result sections, exit0; /root/lattice-resumed-rust.log.
- native network: first657 passed/1 failed (TRACE compiled out in release). Test-only level-aware positive metadata expectations fixed; sensitive marker absence and positive redacted WARN remain unconditional. Rebuilt full network658 passed exit0; /root/lattice-resumed-network-final.log.
- quota focused32 passed; /root/lattice-resumed-quota.log.
- retained native common binary mutation tests9 passed on re-execution; this is retained-binary evidence, not a rebuild or Python-feature wrapper proof (wrapper filter collected0).
- latest target/callback/funding/pending focused83 passed, before new close sizing/protection artifact rebuild.
- signed-base conversion source boundary17 harness tests passed with-D warnings; not yet base storage/caller contract completion.

In-flight: parent constrained-profile Binance Python-feature unit tests proc_2b378824fef6; log /root/lattice-resumed-binance-constrained.log. First fat-LTO build proc_f8c220d446d3 exit101: kernel confirmed OOM kill of rustc. This is not a test result. Canonical thin-LTO/16 codegen units/opt2 retry remains running at this update; do not infer completion.

New close reduction binding: loaded RED missing method; source implementation pending rebuild/loaded GREEN. No lifecycle PASS.

Additional parent work after the complete-suite baseline:
- close owner callback routed through canonical Strategy,34 focused tests passed; commit0c7c97b.
- MMRS exact equal-timestamp equity replay regression RED(history102 vs2), then standalone real-source harness32 passed. Wrapper nonpositive equity currently loaded RED2, source fixed, rebuild queued.
- reported-equity helper with explicit external_cashflow: baseline/positive/halted observation12 passed. This is not an AccountState event caller and does not prove external-flow provenance.
- close reduction binding/source snapshot committed4141eed; authoritative-equity patch+wire committed4d5f1ef.
- baseline module source committed1eada4d and isolated module export committedd2c38e6, preserving unrelated dirty index hunks.

The new test files added since1109 full-suite baseline include intentional loaded REDs awaiting parent installation. Do not present1109 as current-tree full PASS.

Delegation failure recovery: deleg_5eeb4b56 UNKNOWN, no module delivered; parent directly fixed existing canonical helper and tests instead of re-spawning. Hermes official delegation docs state children are process-local and owner exit can lose them; actual reason for owner exit not established. No config modified. Current implementation/build work remains parent-owned; no live children at last query.

Not complete: native NT wheel build/install/loaded exports; final-dispatch fence canonical use; target base-vs-notional contract; close scheduling/economics; dynamic direction caller; account event protection; complete lifecycle/remote acceptance. Local passes do not imply runtime or Production. Prior evidence retained unchanged.
