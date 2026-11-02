# M0 V2 current result — partial, independent Lattice reproducibility verified

Authority latest user explicitly delegates algorithm/policy decisions to Hermes; missing user numerical strategy approval is no longer a blocker. Contract docs/LATTICE-STRATEGY-CONTRACT-V2.md freezes architecture, causal four-family direction, log-return V2 units, same inventory owner budget sequence, entry/invalidation/reversal semantics, UTC flow-adjusted protection policy. This is specification, not algorithm implementation or M4 activation. No strategy knobs inserted into config; old fields preserved pending atomic caller migration.

Actual main-chain position M0 only. M1a onward not executed in this round. No venue HTTP/signature/orders.

Disk prior cleanup verified step1 /root/lattice-disk-cleanup-step1.json.24.55GiB review pool untouched. Current available7.1GiB after independent build, not outdated7.73 claim.

Executed native reproducibility:
1. Current target build cargo+1.98.0 build --offline --locked --release -p lattice-py exit0, /root/lattice-m0-reproduce-build-a.log.
2. Empty independent target /root/lattice-m0-rebuild-target with same command and explicit --target-dir, exit0 after4m45, /root/lattice-m0-independent-build.log.
3. Canonical liblattice_py.so, loaded alias lattice_py.so and independent target liblattice_py.so each3557544bytes and byte-identical SHA25620a3d3c2278351b4d0c2966ddb48cb1b0091b0478f9229b16ef0a618e300eb60. No alias overwritten, no rollback, no canonical dependency cleanup.

This proves Lattice native library reproducible from SAME retained source tree into empty target under current host, NOT complete archived-source/NT wheel release reproducibility. Existing NT extension92e48d502b8c9fe861349343f3b56a92fefa427d2c207e84c91bed2f13dffb6d was built BEFORE unpromoted quarantine edits. Current vendor tree now differs; rebuilding current tree cannot be asserted to reproduce installed NT artifact. Need explicit installed-source overlay/provenance materialization or new frozen native promotion in M0; do not merge M1d drafts silently to close this mismatch.

Remaining earliest M0 gate: complete source+vendor+declarative config provenance package, exact NT installed-source vs draft split, archived-source independent full release verification. Source archive /root/lattice-m0-source-93abcf5.tar.gz remains historical capture, not modified or mislabeled current source. Parameter decision authority resolved; do not ask again. M0 overall NOT_CLOSED. No test counts substitute release evidence.
