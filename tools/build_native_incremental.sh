#!/usr/bin/env bash
# Serial native builds using the existing canonical targets. No installation.
set -euo pipefail
ROOT=/root/lattice-native-integration
MODE=${1:-plan}
case "$MODE" in plan|lattice|nt) ;; *) printf 'Usage: bash %s [plan|lattice|nt]\n' "$0" >&2; exit 2 ;; esac
export CARGO_BUILD_JOBS=1
export UV_CONCURRENT_BUILDS=1
export PYO3_PYTHON="$ROOT/.venv-nt-wheel/bin/python"
# Hold the same coordination lock for either repository.
exec 9>"$ROOT/runtime/native-build.lock"
flock -n 9 || { printf 'Another coordinated native build is running\n' >&2; exit 3; }
if [[ "$MODE" == plan ]]; then
    printf 'Lattice target: %s/target\nNT target: %s/runtime/nt-source-p9/target\n' "$ROOT" "$ROOT"
    printf 'NT: toolchain 1.98.0; existing thin-LTO/16 units/opt-level 2; maturin 1.15.0\n'
    printf 'Build Lattice then NT serially. No clean, new target, profile change, or automatic install.\n'
    df -h "$ROOT"
    exit 0
fi
cd "$ROOT"
printf 'Parent revision: '; git rev-parse HEAD
printf 'Vendor revision: '; git -C vendor/nautilus-trader rev-parse HEAD
printf 'Dirty source remains part of build input; a successful build is not lifecycle acceptance.\n'
df -h "$ROOT"
if [[ "$MODE" == lattice ]]; then
    export CARGO_TARGET_DIR="$ROOT/target"
    # Keep the project-selected toolchain and its existing release profile.
    cargo build --release --locked -p lattice-py
    # Refresh the import filename from the newly built cdylib.
    cp "$CARGO_TARGET_DIR/release/liblattice_py.so" "$CARGO_TARGET_DIR/release/lattice_py.so.new"
    mv -f "$CARGO_TARGET_DIR/release/lattice_py.so.new" "$CARGO_TARGET_DIR/release/lattice_py.so"
    sha256sum "$CARGO_TARGET_DIR/release/liblattice_py.so" "$CARGO_TARGET_DIR/release/lattice_py.so"
else
    export RUSTUP_TOOLCHAIN=1.98.0
    export CARGO_TARGET_DIR="$ROOT/runtime/nt-source-p9/target"
    export CARGO_PROFILE_RELEASE_LTO=thin
    export CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
    export CARGO_PROFILE_RELEASE_OPT_LEVEL=2
    MATURIN=$(command -v maturin)
    [[ "$($MATURIN --version)" == 'maturin 1.15.0' ]] || { printf 'Expected maturin 1.15.0\n' >&2; exit 4; }
    cd "$ROOT/runtime/nt-wheel-packaging"
    # Use the current vendor Python facade as well as canonical Rust source.
    "$MATURIN" build --release --locked \
        --features extension-module,high-precision,mimalloc,redis,tracing-bridge \
        --interpreter "$PYO3_PYTHON" \
        --out "$ROOT/runtime/nt-source-p9/dist-canonical"
    "$PYO3_PYTHON" "$ROOT/tools/package_nt_candidate.py" --wheel \
        "$ROOT/runtime/nt-source-p9/dist-canonical/nautilus_trader-2.0.0rc4-cp312-cp312-manylinux_2_39_x86_64.whl"
    printf 'Wheel built only. Install, API/hash verification and baseline update are separate gates.\n'
fi
