"""Source-boundary contract for the native Binance exchangeInfo limit wire.

This test intentionally does not start or compile the native extension. The parent
build owner validates compilation; this RED/GREEN contract protects the Python/Rust
binding boundary and prevents a Python HTTP or limiter bypass.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUST = ROOT / "vendor/nautilus-trader/crates/adapters/binance/src/python/instruments.rs"
RUST_MODULE = ROOT / "vendor/nautilus-trader/crates/adapters/binance/src/python/mod.rs"
PYTHON = ROOT / "vendor/nautilus-trader/python/nautilus_trader/adapters/binance/instruments.py"
PYTHON_INIT = ROOT / "vendor/nautilus-trader/python/nautilus_trader/adapters/binance/__init__.py"


def test_native_exchange_info_rate_limits_wire_is_exported_without_python_http_bypass() -> None:
    rust = RUST.read_text()
    rust_module = RUST_MODULE.read_text()
    python = PYTHON.read_text()
    python_init = PYTHON_INIT.read_text()

    assert 'name = "_load_binance_rate_limits"' in rust
    assert "BinanceFuturesHttpClient::new" in rust
    assert '"exchangeInfo"' in rust
    assert ".inner()" in rust
    assert "Vec<crate::common::models::BinanceRateLimit>" in rust
    assert "serde_json::to_value(rate_limits)" in rust
    assert "rateLimitType: str" in python
    assert "intervalNum: int" in python
    assert '"requested_at_ns"' in rust
    assert '"received_at_ns"' in rust
    assert "requests" not in python
    assert "urllib" not in python
    assert "_load_binance_rate_limits" in python
    assert "async def load_binance_rate_limits" in python
    assert "load_binance_rate_limits" in python_init
    assert "instruments::py_load_binance_rate_limits" in rust_module
