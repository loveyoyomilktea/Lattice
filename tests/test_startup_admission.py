from __future__ import annotations

import pytest

from scripts.runtime_universe import (
    admit_order,
    parse_account_available_margin,
    parse_leverage_brackets,
    plan_startup_admission,
)


def bracket_response():
    return [{"symbol": "BTCUSDT", "brackets": [
        {"bracket": 1, "initialLeverage": 20, "notionalFloor": "0", "notionalCap": "1000"},
        {"bracket": 2, "initialLeverage": 10, "notionalFloor": "1000", "notionalCap": "5000"},
    ]}]


def test_binance_bracket_and_account_responses_are_parsed_fail_closed():
    parsed = parse_leverage_brackets(bracket_response())
    assert parsed["BTCUSDT"][0]["max_notional"] == "1000"
    assert parsed["BTCUSDT"][0]["initial_margin_rate"] == "0.05"
    assert parse_account_available_margin({"assets": [{"asset": "USDT", "availableBalance": "12.5"}]}) == "12.5"
    with pytest.raises(ValueError):
        parse_account_available_margin({"assets": []})


def test_order_admission_enforces_step_min_max_initial_margin_and_available_margin():
    brackets = parse_leverage_brackets(bracket_response())
    metadata = meta("BTCUSDT", step="0.1", min_notional="10", max_notional="1000")
    assert admit_order(metadata, brackets["BTCUSDT"], price="100", quantity="0.2", available_margin="0.5")["reason"] == "insufficient_available_margin"
    assert admit_order(metadata, brackets["BTCUSDT"], price="100", quantity="10.1", available_margin="100")["reason"] == "quantity_above_max_notional"
    assert admit_order(metadata, brackets["BTCUSDT"], price="100", quantity="0.25", available_margin="100")["reason"] == "quantity_not_aligned"
    accepted = admit_order(metadata, brackets["BTCUSDT"], price="100", quantity="0.2", available_margin="100")
    assert accepted["allowed"] is True
    assert accepted["initial_margin"] == "1"


def test_startup_admission_accepts_raw_account_and_bracket_fixtures():
    result = plan_startup_admission(
        metadata={"BTCUSDT": meta("BTCUSDT", step="0.1")}, requested=("BTCUSDT",),
        desired_quantities={"BTCUSDT": "0.2"}, prices={"BTCUSDT": "100"},
        account={"assets": [{"asset": "USDT", "availableBalance": "2"}]},
        leverage_brackets=bracket_response(),
        per_symbol={"BTCUSDT": {"margin_rate": "0.05"}},
        risk={"gross_budget": "1000", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
    )
    assert result["active_symbols"] == ("BTCUSDT",)


def meta(symbol, *, step="0.001", min_qty="0.001", min_notional="0.1", max_notional="1000"):
    return {"symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3, "filters": [
        {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
        {"filterType": "LOT_SIZE", "stepSize": step, "minQty": min_qty},
        {"filterType": "MIN_NOTIONAL", "notional": min_notional},
        {"filterType": "NOTIONAL", "minNotional": min_notional, "maxNotional": max_notional},
    ]}


def test_startup_admission_quantizes_quantity_and_returns_dynamic_active_symbols():
    result = plan_startup_admission(
        metadata={"BTCUSDT": meta("BTCUSDT"), "ETHUSDT": meta("ETHUSDT")},
        requested=("BTCUSDT", "ETHUSDT"),
        desired_quantities={"BTCUSDT": "0.0129", "ETHUSDT": "0.001"},
        prices={"BTCUSDT": "100", "ETHUSDT": "100"},
        account={"available_margin": "1000"},
        risk={"gross_budget": "1.5", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
        per_symbol={"BTCUSDT": {"liquidity_notional": "1000", "volatility": "0", "margin_rate": "1", "correlation_weight": "0"}, "ETHUSDT": {"liquidity_notional": "1000", "volatility": "0", "margin_rate": "1", "correlation_weight": "0"}},
    )
    assert result["active_symbols"] == ("BTCUSDT", "ETHUSDT")
    assert result["quantities"]["BTCUSDT"] == "0.012"
    assert result["quantities"]["ETHUSDT"] == "0.001"
    assert result["rejected"] == {}


def test_startup_admission_partially_admits_symbols_and_rejects_below_min_notional():
    result = plan_startup_admission(
        metadata={"BTCUSDT": meta("BTCUSDT"), "ETHUSDT": meta("ETHUSDT", min_notional="20")},
        requested=("BTCUSDT", "ETHUSDT"),
        desired_quantities={"BTCUSDT": "0.1", "ETHUSDT": "0.01"},
        prices={"BTCUSDT": "100", "ETHUSDT": "100"},
        account={"available_margin": "1000"},
        risk={"gross_budget": "1000", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
        per_symbol={s: {"liquidity_notional": "1000", "volatility": "0", "margin_rate": "1", "correlation_weight": "0"} for s in ("BTCUSDT", "ETHUSDT")},
    )
    assert result["active_symbols"] == ("BTCUSDT",)
    assert result["rejected"]["ETHUSDT"] == "quantity_below_min_notional"


def test_startup_admission_fails_closed_on_missing_metadata_or_invalid_global_budget():
    with pytest.raises(ValueError, match="metadata"):
        plan_startup_admission(metadata={}, requested=("BTCUSDT",), desired_quantities={"BTCUSDT": "1"}, prices={"BTCUSDT": "100"}, account={"available_margin": "1"}, risk={})
    with pytest.raises(ValueError, match="risk configuration"):
        plan_startup_admission(metadata={"BTCUSDT": meta("BTCUSDT")}, requested=("BTCUSDT",), desired_quantities={"BTCUSDT": "1"}, prices={"BTCUSDT": "100"}, account={"available_margin": "1"}, risk={"gross_budget": "0"})


def test_startup_admission_caps_dynamic_active_budget_at_25_symbols():
    symbols = tuple(f"S{i:02d}USDT" for i in range(26))
    result = plan_startup_admission(
        metadata={s: meta(s) for s in symbols}, requested=symbols,
        desired_quantities={s: "0.001" for s in symbols}, prices={s: "100" for s in symbols},
        account={"available_margin": "1000"},
        risk={"gross_budget": "1000", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
    )
    assert len(result["active_symbols"]) == 25
    assert result["rejected"][symbols[-1]] == "active_symbol_budget_exceeded"


def test_startup_admission_emits_deterministic_risk_receipt_without_orders():
    symbols = ("BTCUSDT", "ETHUSDT")
    kwargs = dict(
        metadata={s: meta(s) for s in symbols}, requested=symbols,
        desired_quantities={s: "0.001" for s in symbols}, prices={s: "100" for s in symbols},
        account={"available_margin": "1000"},
        risk={"gross_budget": "1", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
    )
    first = plan_startup_admission(**kwargs)
    second = plan_startup_admission(**kwargs)
    assert first["status"] == "PASS"
    assert first["requested_count"] == 2
    assert first["admitted_count"] == 2
    assert first["risk_budget"]["gross_budget"] == "1"
    assert first["orders_submitted"] == 0
    assert first["receipt_hash"] == second["receipt_hash"]
    assert len(first["receipt_hash"]) == 64
