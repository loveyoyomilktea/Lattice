from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.binance_rest_safety import SharedRequestGovernor
from scripts.binance_testnet_adapter import (
    BinanceTestnetVenueAdapter,
    FormalMultisymbolLifecycleRunner,
    DEFAULT_TESTNET_SYMBOLS,
    DEFAULT_TESTNET_QUANTITIES,
)


class Response:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FixtureTransport:
    def __init__(self):
        self.calls = []
        self.orders = [{"symbol": "BTCUSDT", "orderId": 7, "clientOrderId": "foreign-order"}]

    def __call__(self, request, timeout=20):
        self.calls.append((request.method, request.full_url))
        path = request.full_url.split("?", 1)[0]
        if path.endswith("/fapi/v2/account"):
            return Response({"canTrade": True})
        if path.endswith("/fapi/v1/openOrders"):
            return Response(self.orders)
        if path.endswith("/fapi/v2/positionRisk"):
            return Response([{"symbol": "BTCUSDT", "positionAmt": "0"}])
        if path.endswith("/fapi/v1/positionSide/dual"):
            return Response({"dualSidePosition": True})
        if path.endswith("/fapi/v1/exchangeInfo"):
            return Response({"symbols": [
                {"symbol": s, "status": "TRADING", "contractType": "PERPETUAL",
                 "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3}
                for s in DEFAULT_TESTNET_SYMBOLS
            ]})
        raise AssertionError(path)


def make_adapter(tmp_path: Path, transport=None):
    return BinanceTestnetVenueAdapter(
        api_key="fixture-key",
        api_secret="fixture-secret",
        base_url="https://testnet.binancefuture.com",
        state_path=tmp_path / "cooldown.json",
        governor=SharedRequestGovernor(tmp_path / "governor.json", max_weight=100, minimum_interval=0),
        transport=transport or FixtureTransport(),
    )


def test_defaults_are_explicit_and_testnet_only():
    assert len(DEFAULT_TESTNET_SYMBOLS) == 25
    assert DEFAULT_TESTNET_SYMBOLS[:10] == ("BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "SOLUSDT", "DOGEUSDT", "ADAUSDT", "TRXUSDT", "LINKUSDT", "AVAXUSDT")
    assert len(DEFAULT_TESTNET_QUANTITIES) == 25
    assert set(DEFAULT_TESTNET_QUANTITIES) == set(DEFAULT_TESTNET_SYMBOLS)
    with pytest.raises(ValueError, match="TESTNET"):
        BinanceTestnetVenueAdapter("k", "s", base_url="https://fapi.binance.com")


def test_fresh_signed_preflight_reads_mode_metadata_and_clean_state(tmp_path):
    transport = FixtureTransport()
    transport.orders = []
    adapter = make_adapter(tmp_path, transport)
    result = adapter.fresh_signed_preflight(symbols=DEFAULT_TESTNET_SYMBOLS, governor=adapter.governor)
    assert result["status"] == "PASS"
    assert result["position_mode"] == "HEDGE"
    assert result["open_orders"] == 0
    assert result["nonzero_positions"] == 0
    assert result["metadata_valid"] is True


def test_cleanup_is_owner_scoped_and_readback_is_independent(tmp_path):
    transport = FixtureTransport()
    adapter = make_adapter(tmp_path, transport)
    result = adapter.cleanup(owner_token="owner-1", symbols=("BTCUSDT",), governor=adapter.governor)
    assert result["canceled_open_orders"] == 0
    readback = adapter.readback(symbols=("BTCUSDT",), governor=adapter.governor)
    assert readback["open_orders"] == 1
    assert all("DELETE" not in call[0] for call in transport.calls)


def test_cleanup_classifies_any_residual_remote_order_as_fail_closed(tmp_path):
    adapter = make_adapter(tmp_path, FixtureTransport())
    result = adapter.cleanup(owner_token="owner-1", symbols=("BTCUSDT",), governor=adapter.governor)
    assert result["status"] == "FAIL_CLOSED_INCIDENT"
    assert result["remaining_open_orders"] == 1


def test_lifecycle_runner_adapter_passes_owner_and_explicit_portfolio():
    calls = []

    def fixture_runner(*, owner_token, symbols, quantities):
        calls.append((owner_token, tuple(symbols), dict(quantities)))
        return {"status": "PASS", "orders_submitted": len(symbols)}

    adapter = FormalMultisymbolLifecycleRunner(execute=fixture_runner)
    result = adapter.run_round(
        owner_token="owner-1", symbols=DEFAULT_TESTNET_SYMBOLS,
        quantities=DEFAULT_TESTNET_QUANTITIES,
    )
    assert result["status"] == "PASS"
    assert calls == [("owner-1", DEFAULT_TESTNET_SYMBOLS, DEFAULT_TESTNET_QUANTITIES)]


def test_lifecycle_runner_does_not_retry_failure():
    attempts = []

    def failing_runner(**kwargs):
        attempts.append(kwargs)
        raise RuntimeError("fixture failure")

    adapter = FormalMultisymbolLifecycleRunner(execute=failing_runner)
    with pytest.raises(RuntimeError, match="fixture failure"):
        adapter.run_round(owner_token="owner-1", symbols=("BTCUSDT",), quantities={"BTCUSDT": "0.001"})
    assert len(attempts) == 1


def test_subprocess_runner_fail_closes_for_nonempty_stderr_with_zero_exit(tmp_path):
    script = tmp_path / "runner.py"
    script.write_text("import sys; sys.stderr.write('diagnostic warning\\n')\n")
    runner = FormalMultisymbolLifecycleRunner(script=script)
    with pytest.raises(RuntimeError, match="RUNNER_STDERR_NONEMPTY"):
        runner.run_round(owner_token="owner-1", symbols=("BTCUSDT",), quantities={"BTCUSDT": "0.001"})


@pytest.mark.parametrize("marker", ["OrderRejected", "OrderDenied", "PendingExceedsExposure", "-2027", "client ID budget", "NOTIONAL_BELOW_MINIMUM", "segfault"])
def test_subprocess_runner_fail_closes_for_safety_markers(tmp_path, marker):
    script = tmp_path / "runner.py"
    script.write_text("print(" + repr(marker) + ")\n")
    runner = FormalMultisymbolLifecycleRunner(script=script)
    with pytest.raises(RuntimeError, match="FAIL_CLOSED_RUNNER_OUTPUT"):
        runner.run_round(owner_token="owner-1", symbols=("BTCUSDT",), quantities={"BTCUSDT": "0.001"})
