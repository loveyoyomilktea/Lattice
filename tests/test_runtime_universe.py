from __future__ import annotations

import pytest

from scripts.runtime_universe import PortfolioRiskController, RuntimeUniverse, resolve_runtime_universe


def _row(symbol: str, **overrides):
    row = {
        "symbol": symbol,
        "status": "TRADING",
        "contractType": "PERPETUAL",
        "quoteAsset": "USDT",
        "pricePrecision": 2,
        "quantityPrecision": 3,
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": "0.01"},
            {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"},
        ],
    }
    row.update(overrides)
    return row


def test_runtime_universe_resolves_metadata_and_initializes_isolated_state():
    result = resolve_runtime_universe(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT"), _row("BREAKUSDT", status="BREAK")]},
        requested=("BTCUSDT", "ETHUSDT"),
    )
    assert result["symbols"] == ("BTCUSDT", "ETHUSDT")
    assert result["metadata"]["BTCUSDT"]["tick_size"] == 0.01
    assert result["metadata"]["ETHUSDT"]["step_size"] == 0.001
    assert result["rejected"] == {}
    assert result["state_symbols"] == ("BTCUSDT", "ETHUSDT")


def test_runtime_universe_rejects_invalid_metadata_atomically():
    with pytest.raises(ValueError, match="metadata"):
        resolve_runtime_universe(
            {"symbols": [_row("BTCUSDT"), _row("BTCUSDT")]},
            requested=("BTCUSDT",),
        )
    with pytest.raises(ValueError, match="LOT_SIZE"):
        resolve_runtime_universe(
            {"symbols": [_row("BTCUSDT", filters=[{"filterType": "PRICE_FILTER", "tickSize": "0.01"}])]},
            requested=("BTCUSDT",),
        )


def test_runtime_universe_hot_add_creates_isolated_state_and_duplicate_is_atomic():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}, requested=("BTCUSDT",)
    )
    runtime.state_for("BTCUSDT").signal_sequence = 7
    assert runtime.apply_hot_changes({"ETHUSDT": "add"}) == (True, "applied")
    assert runtime.symbols == ("BTCUSDT", "ETHUSDT")
    assert runtime.state_for("ETHUSDT").signal_sequence == 0
    assert runtime.state_for("BTCUSDT").signal_sequence == 7
    before = runtime.snapshot()
    assert runtime.apply_hot_changes({"ETHUSDT": "add"}) == (False, "already_exists")
    assert runtime.snapshot() == before


def test_runtime_universe_remove_requires_draining_and_clean_reconciliation():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}, requested=("BTCUSDT", "ETHUSDT")
    )
    assert runtime.apply_hot_changes({"BTCUSDT": "remove"}) == (False, "must_drain_before_removal")
    assert runtime.apply_hot_changes({"BTCUSDT": "drain"}) == (True, "applied")
    runtime.state_for("BTCUSDT").owned_open_orders = 1
    before = runtime.snapshot()
    assert runtime.apply_hot_changes({"BTCUSDT": "remove"}) == (False, "owned_orders_remain")
    assert runtime.snapshot() == before
    runtime.state_for("BTCUSDT").owned_open_orders = 0
    runtime.state_for("BTCUSDT").nonzero_positions = 1
    assert runtime.apply_hot_changes({"BTCUSDT": "remove"}) == (False, "nonzero_position_remains")
    runtime.state_for("BTCUSDT").nonzero_positions = 0
    runtime.state_for("BTCUSDT").reconciled = True
    assert runtime.apply_hot_changes({"BTCUSDT": "remove"}) == (True, "applied")
    assert runtime.symbols == ("ETHUSDT",)


def test_runtime_universe_unknown_and_multi_change_failure_leave_state_unchanged():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}, requested=("BTCUSDT", "ETHUSDT")
    )
    before = runtime.snapshot()
    assert runtime.apply_hot_changes({"SOLUSDT": "add", "BTCUSDT": "drain"}) == (False, "unknown_instrument")
    assert runtime.snapshot() == before


def test_runtime_universe_receipt_sequence_adds_drains_reconciles_and_removes():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}, requested=("BTCUSDT",)
    )
    assert runtime.apply_hot_changes({"ETHUSDT": "add"}) == (True, "applied")
    assert runtime.apply_hot_changes({"BTCUSDT": "drain"}) == (True, "applied")
    runtime.state_for("BTCUSDT").reconciled = True
    assert runtime.apply_hot_changes({"BTCUSDT": "remove"}) == (True, "applied")
    assert runtime.symbols == ("ETHUSDT",)


def test_metadata_refresh_updates_active_metadata_without_resetting_runtime_state():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}, requested=("BTCUSDT",)
    )
    runtime.state_for("BTCUSDT").signal_sequence = 9
    refreshed = _row("BTCUSDT", filters=[
        {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
        {"filterType": "LOT_SIZE", "stepSize": "0.010", "minQty": "0.010"},
    ])
    assert runtime.refresh_metadata({"symbols": [refreshed, _row("ETHUSDT")]}) == (True, "refreshed")
    assert runtime.metadata["BTCUSDT"]["tick_size"] == 0.1
    assert runtime.state_for("BTCUSDT").signal_sequence == 9


def test_metadata_refresh_failure_is_atomic_and_reconciliation_fail_closed():
    runtime = RuntimeUniverse.from_metadata(
        {"symbols": [_row("BTCUSDT")]}, requested=("BTCUSDT",)
    )
    before = runtime.snapshot()
    assert runtime.refresh_metadata({"symbols": [_row("BTCUSDT", filters=[])]}) == (False, "metadata_invalid")
    assert runtime.snapshot() == before
    assert runtime.reconcile("BTCUSDT", owned_open_orders=1, nonzero_positions=0) == (False, "orders_remain")
    assert runtime.state_for("BTCUSDT").reconciled is False
    assert runtime.reconcile("BTCUSDT", owned_open_orders=0, nonzero_positions=0) == (True, "terminal_clean")
    assert runtime.state_for("BTCUSDT").reconciled is True


def test_portfolio_controller_returns_dynamic_budgets_and_fail_closes_invalid_input():
    controller = PortfolioRiskController(
        gross_budget=100.0, net_budget=100.0, pending_budget=50.0,
        volatility_budget=20.0, concentration_limit=0.75,
        liquidity_fraction=0.5, available_margin=1000.0,
    )
    result = controller.evaluate([
        {"symbol": "BTCUSDT", "position": 0.0, "pending_buy": 0.0,
         "pending_sell": 0.0, "candidate": 0.1, "is_buy": True,
         "mark": 100.0, "liquidity": 1000.0, "volatility": 0.1,
         "margin_rate": 0.1, "correlation_weight": 1.0},
    ])
    assert result["decision"] == "allowed"
    assert result["utilization"]["gross"] == 0.1
    with pytest.raises(ValueError):
        controller.evaluate([{**result["inputs"][0], "mark": float("nan")}])
