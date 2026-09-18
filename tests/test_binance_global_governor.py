from __future__ import annotations

import json
import multiprocessing

import pytest

from scripts.binance_rest_safety import (
    BinanceRateLimitBlocked,
    SharedRequestGovernor,
    SharedReadbackCoordinator,
    safe_urlopen,
)


def _governor_worker(path):
    governor = SharedRequestGovernor(path, max_weight=1, window_seconds=60, minimum_interval=0)
    try:
        governor.acquire("signed:GET:/fapi/v1/openOrders", weight=1, now=1000)
        return "allowed"
    except BinanceRateLimitBlocked:
        return "blocked"


def test_shared_governor_enforces_weight_budget_across_instances(tmp_path):
    ledger = tmp_path / "governor.json"
    first = SharedRequestGovernor(ledger, max_weight=3, window_seconds=60, minimum_interval=0)
    second = SharedRequestGovernor(ledger, max_weight=3, window_seconds=60, minimum_interval=0)

    first.acquire("signed:GET:/fapi/v1/openOrders", weight=2, now=1000)
    with pytest.raises(BinanceRateLimitBlocked, match="shared request weight budget"):
        second.acquire("signed:GET:/fapi/v2/positionRisk", weight=2, now=1001)

    state = json.loads(ledger.read_text())
    assert state["used_weight"] == 2
    assert state["categories"] == {"signed:GET:/fapi/v1/openOrders": 1}


def test_unknown_endpoint_weight_fails_closed():
    from scripts.binance_rest_safety import endpoint_weight
    with pytest.raises(BinanceRateLimitBlocked, match="unknown Binance endpoint weight"):
        endpoint_weight("signed:GET:/fapi/v1/unknown")


def test_shared_governor_quarantine_blocks_other_instance_before_transport(tmp_path):
    ledger = tmp_path / "governor.json"
    first = SharedRequestGovernor(ledger, max_weight=10, window_seconds=60, minimum_interval=0)
    second = SharedRequestGovernor(ledger, max_weight=10, window_seconds=60, minimum_interval=0)
    first.quarantine(status=418, cooldown_until=2000, now=1000)

    calls = []
    import urllib.request
    request = urllib.request.Request("https://example.test")
    with pytest.raises(BinanceRateLimitBlocked):
        second.acquire("signed:GET:/fapi/v1/openOrders", now=1000)
    assert calls == []


def test_shared_governor_uses_single_global_ledger_for_processes(tmp_path):
    ledger = tmp_path / "governor.json"

    with multiprocessing.Pool(2) as pool:
        results = pool.map(_governor_worker, [ledger, ledger])
    assert sorted(results) == ["allowed", "blocked"]


def test_http_418_stops_all_followup_transport_calls(tmp_path):
    state = tmp_path / "cooldown.json"
    governor = SharedRequestGovernor(tmp_path / "governor.json", max_weight=10, window_seconds=60, minimum_interval=0)
    calls = []

    def transport(*_args, **_kwargs):
        calls.append(1)
        raise __import__("urllib.error").error.HTTPError(
            "https://example.test", 418, "teapot", {}, __import__("io").BytesIO(b"{}")
        )

    import urllib.request
    request = urllib.request.Request("https://example.test")
    with pytest.raises(BinanceRateLimitBlocked):
        safe_urlopen(request, state_path=state, governor=governor, transport=transport, category="signed:GET:/fapi/v1/openOrders")
    with pytest.raises(BinanceRateLimitBlocked):
        safe_urlopen(request, state_path=state, governor=governor, transport=transport, category="signed:GET:/fapi/v1/openOrders")
    assert calls == [1]


def test_readback_coordinator_single_flights_and_reuses_fresh_value(tmp_path):
    coordinator = SharedReadbackCoordinator(tmp_path / "readback.json", ttl_seconds=1)
    calls = []

    def load():
        calls.append(1)
        return {"open_orders": []}

    assert coordinator.get("account-A:openOrders", load, now=1000) == {"open_orders": []}
    assert coordinator.get("account-A:openOrders", load, now=1000.5) == {"open_orders": []}
    assert calls == [1]
    assert coordinator.get("account-A:openOrders", load, now=1002) == {"open_orders": []}
    assert calls == [1, 1]


def test_readback_ledger_corruption_fails_closed(tmp_path):
    path = tmp_path / "readback.json"
    path.write_text("not-json")
    coordinator = SharedReadbackCoordinator(path)
    with pytest.raises(BinanceRateLimitBlocked, match="readback"):
        coordinator.get("account-A:openOrders", lambda: [])
