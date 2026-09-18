from __future__ import annotations

import io
import json
import urllib.error

import pytest

from scripts.binance_rest_safety import (
    BinanceRateLimitBlocked,
    RequestBudget,
    ensure_not_blocked,
    record_http_limit,
    safe_urlopen,
)


def test_http_418_persists_cooldown_and_never_returns(monkeypatch, tmp_path):
    state = tmp_path / "cooldown.json"
    monkeypatch.setattr("scripts.binance_rest_safety.time.time", lambda: 1_000.0)
    error = urllib.error.HTTPError(
        "https://testnet.binancefuture.com/fapi/v2/positionRisk",
        418,
        "I'm a teapot",
        {"Retry-After": "120"},
        io.BytesIO(b'{"code":-1003}'),
    )
    with pytest.raises(BinanceRateLimitBlocked):
        record_http_limit(error, state)
    payload = json.loads(state.read_text())
    assert payload["status"] == 418
    assert payload["cooldown_until"] == 1120
    with pytest.raises(BinanceRateLimitBlocked):
        ensure_not_blocked(state, now=1001)


def test_manual_quarantine_blocks_before_any_request(tmp_path):
    state = tmp_path / "cooldown.json"
    state.write_text(json.dumps({"manual_blocked": True, "status": 418}))
    with pytest.raises(BinanceRateLimitBlocked):
        ensure_not_blocked(state)


def test_http_429_without_metadata_uses_conservative_cooldown(monkeypatch, tmp_path):
    state = tmp_path / "cooldown.json"
    monkeypatch.setattr("scripts.binance_rest_safety.time.time", lambda: 2_000.0)
    error = urllib.error.HTTPError("https://example", 429, "too many", {}, io.BytesIO(b""))
    with pytest.raises(BinanceRateLimitBlocked):
        record_http_limit(error, state)
    payload = json.loads(state.read_text())
    assert payload["retry_after_seconds"] == 60


def test_request_budget_snapshot_records_configuration_usage_remaining_and_categories():
    budget = RequestBudget(3)

    budget.consume("signed:GET:/fapi/v2/account")
    budget.consume("signed:GET:/fapi/v1/openOrders")

    assert budget.snapshot() == {
        "configured": 3,
        "used": 2,
        "remaining": 1,
        "categories": {
            "signed:GET:/fapi/v1/openOrders": 1,
            "signed:GET:/fapi/v2/account": 1,
        },
    }


def test_request_budget_blocks_before_network_call(monkeypatch, tmp_path):
    state = tmp_path / "cooldown.json"
    budget = RequestBudget(2)
    calls = []
    monkeypatch.setattr("scripts.binance_rest_safety._acquire_request_slot", lambda *args, **kwargs: calls.append("slot"))
    monkeypatch.setattr("scripts.binance_rest_safety.urllib.request.urlopen", lambda *args, **kwargs: calls.append("network"))
    request = urllib.request.Request("https://example.test")

    safe_urlopen(request, budget=budget, state_path=state, category="signed:GET:/fapi/v1/openOrders")
    safe_urlopen(request, budget=budget, state_path=state, category="signed:GET:/fapi/v1/openOrders")
    with pytest.raises(BinanceRateLimitBlocked, match="request budget exhausted"):
        safe_urlopen(request, budget=budget, state_path=state, category="signed:GET:/fapi/v1/openOrders")

    assert calls == ["network", "network"]


def test_418_opens_circuit_and_blocks_followup_even_with_budget(monkeypatch, tmp_path):
    state = tmp_path / "cooldown.json"
    budget = RequestBudget(3)
    calls = []
    error = urllib.error.HTTPError("https://example.test", 418, "teapot", {}, io.BytesIO(b"{}"))

    def fail_once(*args, **kwargs):
        calls.append("network")
        raise error

    monkeypatch.setattr("scripts.binance_rest_safety.urllib.request.urlopen", fail_once)
    request = urllib.request.Request("https://example.test")

    with pytest.raises(BinanceRateLimitBlocked):
        safe_urlopen(request, budget=budget, state_path=state, category="signed:GET:/fapi/v1/openOrders")
    with pytest.raises(BinanceRateLimitBlocked):
        safe_urlopen(request, budget=budget, state_path=state, category="signed:GET:/fapi/v1/openOrders")

    assert calls == ["network"]
