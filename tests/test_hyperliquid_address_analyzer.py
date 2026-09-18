from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.hyperliquid_address_analyzer import HyperliquidAddressAnalyzer, analyze_address


FIXTURE = Path(__file__).parent / "fixtures" / "hyperliquid_address.json"


def fixture_payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text())


def test_analyzer_reports_execution_mix_breadth_snapshot_and_pnl():
    report = analyze_address("0xabc", fixture_payload())

    assert report["address"] == "0xabc"
    assert report["execution"]["maker_count"] == 2
    assert report["execution"]["taker_count"] == 1
    assert report["execution"]["maker_notional"] == pytest.approx(310.0)
    assert report["execution"]["taker_notional"] == pytest.approx(200.0)
    assert report["execution"]["maker_taker_ratio"] == pytest.approx(1.55)
    assert report["orders"]["alo_count"] == 2
    assert report["orders"]["order_count"] == 3
    assert report["orders"]["alo_ratio"] == pytest.approx(2 / 3)
    assert report["breadth"]["fill_coins"] == ["BTC", "ETH"]
    assert report["breadth"]["order_coins"] == ["BTC", "ETH", "SOL"]
    assert report["snapshot"]["gross_position_value"] == pytest.approx(250.0)
    assert report["snapshot"]["net_position_value"] == pytest.approx(50.0)
    assert report["pnl"]["fees"] == pytest.approx(0.60)
    assert report["pnl"]["funding"] == pytest.approx(-0.25)
    assert report["pnl"]["closed_pnl"] == pytest.approx(1.25)


def test_analyzer_warns_when_sources_are_missing_or_mixed():
    payload = fixture_payload()
    payload.pop("portfolio")
    payload["userFills"] = payload["userFills"][:1]
    report = analyze_address("0xabc", payload, requested_limit=1)

    assert any("portfolio" in warning for warning in report["warnings"])
    assert any("truncated" in warning for warning in report["warnings"])
    assert any("closedPnl" in warning for warning in report["warnings"])


def test_client_uses_only_info_post_and_all_six_read_only_types():
    calls: list[dict[str, object]] = []

    def transport(payload: dict[str, object]) -> object:
        calls.append(payload)
        return []

    HyperliquidAddressAnalyzer(transport).fetch("0xabc")
    assert [call["type"] for call in calls] == [
        "userFills", "historicalOrders", "clearinghouseState",
        "portfolio", "userFees", "userFunding",
    ]
    assert all(call["user"] == "0xabc" for call in calls)
