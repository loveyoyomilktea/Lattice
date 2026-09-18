#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

python3 -m json.tool docs/provenance.json >/dev/null
cargo test --workspace
cargo fmt --all -- --check

printf '%s\n' '{"baseline":"PASS","provenance":"PASS","cargo_test":"PASS","cargo_fmt_check":"PASS","execution_enabled":false}'
