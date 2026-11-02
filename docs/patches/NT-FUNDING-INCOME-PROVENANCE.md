# Funding income patch provenance (not a loaded artifact)

Vendor base: 8650f203c0d7af7357aef8c1b2f016a7d4be27a6.

nt-funding-income-native.patch contains the typed raw/facade GET income methods, six native HTTP tests, and a cfg(test) annotation for the pre-existing membership_command test-only wrapper. The annotation fixes a -Ddead_code blocker; production callers use membership_command_recorded. No warning policy relaxed.

nt-funding-income-python.patch contains only the new income module/registration/export. Its contextual base includes the pre-existing position-risk registration/export dirty changes, which it neither includes as added lines nor removes. Existing instruments.rs/instruments.py dirty changes remain outside these patches. Both patches passed reverse --check against the source tree when captured; never apply them blindly to another base.

Verified: cargo +1.98.0 release/offline/jobs1 using runtime/nt-source-p9/target, six income HTTP tests passed, exit0; log /tmp/lattice-funding-native-validation-retry.log. These use local servers and dummy fixture credentials, not real venue requests. USD-M/COIN-M raw/facade, missing credentials, venue error propagation covered.

Verified additionally: Python-feature library check exit0 (`/tmp/lattice-funding-python-check.log`). Current native futures suite256 passed/0 failed (`/tmp/lattice-current-native-futures-full.log`), executable SHA256 a96938611f452a5205dc65b1ed38ed7bf1f979b48d5b8f33a8d74314b32650a4. This executable is not the loaded wheel.

Python-feature futures integration compile passed, exit0 (`/tmp/lattice-funding-python-integration-recheck.log`). Broad Python-feature --tests compile FAILED (`/tmp/lattice-funding-python-tests-check.log`): pre-existing instruments.rs financing_tests calls undefined financing_facts at line180. New income pure unit tests have NOT executed. Narrow integration check does not resolve this blocker; no tests were removed or disabled. One initial narrow check timed out exit124; incremental retry succeeded.

Pending: approval and independent repair of the unrelated financing snapshot gap; pure binding unit tests execution; frozen integrated source provenance and canonical wheel build; loaded export acceptance; canonical funding cashflow consumer with dedupe, bounded completeness and no strategy attribution inference. Endpoint configured environment is explicitly not remote proof. Source binding creates the existing native HTTP facade with explicit config; review shared execution owner/quota integration before canonical use. No Python REST implementation.

Security review follow-up: configured_environment/endpoint_override_used are separate from venue_environment_verified=false. New funding_error.rs maps config/client/request errors to a fixed public message without formatting upstream errors. Independent rustc RED (missing helper) -> GREEN (1 passed) verifies a Display implementation which panics if formatted is never invoked; dummy authentication text is not returned. Python-feature/futures compile recheck exit0 in /tmp/lattice-funding-error-check.log. This proves the new binding error boundary, not inherited native logging or a loaded Python exception path. Python patch refreshed and reverse --check passed.

Loaded canonical wheel does not have the export: tests/funding_income_loaded_acceptance.py currently RED. No binding/wheel/runtime completion claim. No Production orders or account probes authorized or performed by these tests.
