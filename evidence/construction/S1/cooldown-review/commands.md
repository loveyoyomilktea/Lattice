# S1 cooldown review execution log

Created UTC: 2026-10-21T07:16:54.650546+00:00

Environment: `CARGO_TARGET_DIR=/root/lattice-native-integration/target CARGO_BUILD_JOBS=1 CARGO_PROFILE_DEV_DEBUG=0`; Cargo feature `serde`; debug test profile (not release).

## RED active V2 loss expiry
- Recorded at UTC: 2026-10-21T07:16:54.650546+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde s1_v2_loss_is_rechecked_when_cooldown_expires -- --exact risk::circuit_breaker::s1_v2_tests::s1_v2_loss_is_rechecked_when_cooldown_expires`
- Exit: 101
- Output: Expected assertion failure: expired cooldown must re-evaluate still-breached V2 risk.

## RED restored V2 loss expiry
- Recorded at UTC: 2026-10-21T07:16:54.650546+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde s1_restored_v2_loss_cooldown_is_rechecked_when_expired -- --exact risk::circuit_breaker::s1_v2_tests::s1_restored_v2_loss_cooldown_is_rechecked_when_expired`
- Exit: 101
- Output: Expected assertion failure: restored expired cooldown must re-evaluate still-breached V2 risk.

## GREEN active V2 loss expiry
- Recorded at UTC: 2026-10-21T07:16:54.650546+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde s1_v2_loss_is_rechecked_when_cooldown_expires -- --exact risk::circuit_breaker::s1_v2_tests::s1_v2_loss_is_rechecked_when_cooldown_expires`
- Exit: 0
- Output: 1 passed.

## GREEN restored V2 loss expiry
- Recorded at UTC: 2026-10-21T07:16:54.650546+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde s1_restored_v2_loss_cooldown_is_rechecked_when_expired -- --exact risk::circuit_breaker::s1_v2_tests::s1_restored_v2_loss_cooldown_is_rechecked_when_expired`
- Exit: 0
- Output: 1 passed.

## FULL crate tests + doctests
- Recorded at UTC: 2026-10-21T07:16:54.650546+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde`
- Exit: 0
- Output: 649 unit tests passed; 157 doctests passed, 11 ignored; integration target 0 tests.

## Boundaries
- Native crate tests only; no live/Testnet/Production proof.
- No release build, no network, no commit.
- No changes outside the scoped vendor source file and evidence directory.

## Focused suite after final formatting
- Recorded at UTC: 2026-10-21T07:17:36.564183+00:00
- Command: `cargo test --manifest-path vendor/market-maker-rs/Cargo.toml --features serde s1_v2_tests`
- Exit: 0
- Output: 11 passed; 0 failed.

## Formatting
- Command: `rustfmt --edition 2024 vendor/market-maker-rs/src/risk/circuit_breaker.rs; cargo fmt --manifest-path vendor/market-maker-rs/Cargo.toml -- --check`
- Exit: 0 (crate requires Rust 2024 edition).
- Initial plain rustfmt default failed edition parsing (exit 1); corrected invocation passed.
