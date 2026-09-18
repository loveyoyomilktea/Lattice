from __future__ import annotations

import pytest
from decimal import Decimal
from types import SimpleNamespace
from nautilus_trader.model import Price

from scripts.nt_rc4_formal_testnet_multisymbol import (
    DEFAULT_DEVELOPMENT_FIXTURE_SYMBOLS,
    parse_entry_quantity_map,
    parse_symbols,
    quantities_for_symbols,
    reconnect_endpoint,
    reconnect_count,
    entry_price,
    entry_price_for_symbol,
    entry_mid_price,
    mid_markout_bps,
    execution_price_deviation_bps,
    summarize_markouts,
    validate_markout_sample,
    summarize_markouts_with_gate,
    summarize_attribution,
    execution_fill_fields,
    request_terminal_shutdown,
    entry_order_timeout_quotes,
    entry_order_expired,
    entry_order_requires_cancel_before_flatten,
    flatten_waits_for_entry_terminal,
    all_symbol_entries_terminal,
    format_order_quantity,
    cli_parser,
    position_mode_from_remote_response,
    metadata_valid_for_symbols,
    remote_state_readback,
    observed_symbol_state,
    classify_observed_cohort,
    cleanup_identity,
    client_order_id_for,
    order_matches_scope,
)


def test_client_order_id_is_bounded_and_scope_consistent():
    client_id = client_order_id_for("life", "owner", "BTCUSDT")
    assert client_id == "lc-life-owner-BTCU"
    assert len(client_id) <= 36
    assert order_matches_scope({"clientOrderId": client_id}, "life", "owner")


def test_client_order_id_rejects_overlong_scope_instead_of_truncating():
    with pytest.raises(ValueError, match="36"):
        client_order_id_for("l" * 20, "o" * 20, "BTCUSDT")


def test_cleanup_identity_uses_bounded_tokens():
    lifecycle_id, owner_token = cleanup_identity()
    assert len(f"lc-{lifecycle_id}-{owner_token}-BTCU") <= 36
def test_mixed_observed_cohort_remains_partial_observation_only():
    states = [
        {"entry": "filled_maker", "flatten": "reduce_only_taker", "terminal": "flat", "fixture_conformance": True},
        {"entry": "timeout_canceled", "flatten": "none", "terminal": "canceled", "fixture_conformance": True},
    ]
    assert classify_observed_cohort(states, configured_symbols=2) == {
        "status": "PARTIAL_COHORT_OBSERVATION_ONLY",
        "valid_attribution_samples": 1,
        "configured_symbols": 2,
        "fixture_conformance": False,
        "profitability_claim": "NONE",
    }


def test_cohort_does_not_upgrade_duplicate_symbol_for_missing_symbol():
    states = [
        {"symbol": "BTCUSDT", "entry": "filled_maker", "flatten": "reduce_only_taker", "terminal": "flat", "fixture_conformance": True},
        {"symbol": "BTCUSDT", "entry": "filled_maker", "flatten": "reduce_only_taker", "terminal": "flat", "fixture_conformance": True},
    ]
    result = classify_observed_cohort(
        states,
        configured_symbols=2,
        configured_symbol_names=("BTCUSDT", "ETHUSDT"),
    )
    assert result["status"] == "PARTIAL_COHORT_OBSERVATION_ONLY"
    assert result["fixture_conformance"] is False


def test_observed_symbol_state_marks_fully_filled_flat_tracker_as_flat_without_entry_terminal():
    import scripts.nt_rc4_formal_testnet_multisymbol as runner
    state = SimpleNamespace(
        entry_quantity=0.001,
        entry_terminal=False,
        flatten_quantity=0.001,
        flatten_orders={"flatten": SimpleNamespace(is_reduce_only=True)},
        tracker=SimpleNamespace(is_flat=lambda: True),
        reconnect_requests=0,
        errors=[],
    )
    result = runner.observed_symbol_state(state, configured_quantity="0.001", reconnect_mode="trading")
    assert result["terminal"] == "flat"


    filled = SimpleNamespace(
        symbol="BTCUSDT",
        entry_quantity=0.001,
        entry_terminal=True,
        flatten_quantity=0.001,
        flatten_orders={"flatten-1": SimpleNamespace(is_reduce_only=True)},
        tracker=SimpleNamespace(is_flat=lambda: True),
        reconnect_requests=1,
        entry_reference_mid=100.0,
        horizon_reference_mid=100.1,
        errors=[],
    )
    result = observed_symbol_state(filled, configured_quantity="0.001", reconnect_mode="trading")
    assert result == {
        "entry": "filled_maker",
        "actual_filled_quantity": 0.001,
        "flatten": "reduce_only_taker",
        "flatten_filled_quantity": 0.001,
        "terminal": "flat",
        "reconnect_mode": "trading",
        "active_position_during_reconnect": True,
        "fixture_conformance": True,
        "errors": [],
    }


def test_remote_state_readback_counts_orders_and_positions(monkeypatch):
    import scripts.nt_rc4_formal_testnet_multisymbol as runner

    responses = {
        "/fapi/v1/openOrders": [{"symbol": "BTCUSDT"}],
        "/fapi/v2/positionRisk": [{"symbol": "BTCUSDT", "positionAmt": "0.001"}, {"symbol": "ETHUSDT", "positionAmt": "0"}],
    }
    monkeypatch.setattr(runner, "signed_get", lambda path, key, secret: responses[path])
    assert remote_state_readback("redacted-key", "redacted-secret") == {
        "open_orders": 1,
        "nonzero_positions": 1,
        "remote_state_nonempty": True,
    }


def test_flatten_waits_for_entry_terminal_before_submission():
    assert flatten_waits_for_entry_terminal(entry_active=True, entry_terminal=False) is True
    assert flatten_waits_for_entry_terminal(entry_active=False, entry_terminal=False) is False
    assert flatten_waits_for_entry_terminal(entry_active=True, entry_terminal=True) is False


def test_entry_order_is_required_to_cancel_before_flatten():
    assert entry_order_requires_cancel_before_flatten(entry_active=True, entry_terminal=False) is True
    assert entry_order_requires_cancel_before_flatten(entry_active=False, entry_terminal=False) is False
    assert entry_order_requires_cancel_before_flatten(entry_active=True, entry_terminal=True) is False


def test_partial_entry_terminal_finalization_uses_actual_fill_and_does_not_overflatten():
    import scripts.nt_rc4_formal_testnet_multisymbol as runner

    class Tracker:
        def __init__(self):
            self.finalized = False
            self.flattened = 0.0004

        def finalize_entry(self):
            self.finalized = True

        def is_flat(self):
            return self.finalized and abs(self.flattened - 0.0004) < 1e-12

    state = SimpleNamespace(
        order=SimpleNamespace(client_order_id="entry-1"),
        flatten_orders={},
        entry_terminal=False,
        entry_quantity=0.0004,
        pending_flatten_quantity=0.0,
        tracker=Tracker(),
        errors=[],
    )
    strategy = runner.FormalMultiSymbolStrategy.__new__(runner.FormalMultiSymbolStrategy)
    strategy.states = {"BTCUSDT": state}
    strategy.shutdown_system = lambda _reason: None

    strategy.on_order_canceled(SimpleNamespace(client_order_id="entry-1"))

    assert state.tracker.finalized is True
    assert state.entry_quantity == 0.0004
    assert state.errors == []


def test_order_accepted_callback_does_not_perform_signed_remote_readback(monkeypatch):
    import scripts.nt_rc4_formal_testnet_multisymbol as runner
    order = SimpleNamespace(client_order_id="entry-1")
    state = SimpleNamespace(
        order=order,
        flatten_orders={},
        remote_readbacks=[],
        errors=[],
    )
    strategy = runner.FormalMultiSymbolStrategy.__new__(runner.FormalMultiSymbolStrategy)
    strategy.states = {"BTCUSDT": state}
    monkeypatch.setattr(runner, "load_credentials", lambda: (_ for _ in ()).throw(AssertionError("credentials loaded in callback")))
    monkeypatch.setattr(runner, "remote_state_readback", lambda *_: (_ for _ in ()).throw(AssertionError("remote readback in callback")))

    strategy.on_order_accepted(SimpleNamespace(client_order_id="entry-1"))

    assert state.remote_readbacks == []
    assert state.errors == []


    import scripts.nt_rc4_formal_testnet_multisymbol as runner

    responses = {
        "/fapi/v2/account": {"canTrade": True},
        "/fapi/v1/openOrders": [],
        "/fapi/v2/positionRisk": [{"positionAmt": "0"}],
        "/fapi/v1/positionSide/dual": {"dualSidePosition": True},
    }
    monkeypatch.setattr(runner, "signed_get", lambda path, key, secret: responses[path])
    monkeypatch.setattr(
        runner,
        "public_exchange_info",
        lambda: {"symbols": [
            {"symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 4},
            {"symbol": "ETHUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3},
        ]},
    )
    calls = []

    def native_gate(*args):
        calls.append(args)
        return "allowed"

    monkeypatch.setattr(runner, "evaluate_native_testnet_preflight", native_gate)
    result = runner.preflight("redacted-key", "redacted-secret", ("BTCUSDT", "ETHUSDT"))
    assert result["position_mode"] == "HEDGE"
    assert calls == [("TESTNET", True, "HEDGE", "HEDGE", True, 0, 0, True)]


def test_preflight_uses_runtime_symbol_fixture_for_metadata_gate(monkeypatch):
    import scripts.nt_rc4_formal_testnet_multisymbol as runner

    responses = {
        "/fapi/v2/account": {"canTrade": True},
        "/fapi/v1/openOrders": [],
        "/fapi/v2/positionRisk": [{"positionAmt": "0"}],
        "/fapi/v1/positionSide/dual": {"dualSidePosition": True},
    }
    monkeypatch.setattr(runner, "signed_get", lambda path, key, secret: responses[path])
    monkeypatch.setattr(
        runner,
        "public_exchange_info",
        lambda: {"symbols": [{"symbol": "SOLUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 2}]},
    )
    calls = []
    monkeypatch.setattr(runner, "evaluate_native_testnet_preflight", lambda *args: calls.append(args) or "allowed")
    result = runner.preflight("redacted-key", "redacted-secret", ("SOLUSDT",))
    assert result["metadata_valid"] is True
    assert calls[0][-1] is True



    info = {
        "symbols": [
            {"symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 4},
            {"symbol": "ETHUSDT", "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3},
        ]
    }
    assert metadata_valid_for_symbols(info, ("BTCUSDT", "ETHUSDT"))
    assert not metadata_valid_for_symbols(info, ("BTCUSDT", "SOLUSDT"))
    info["symbols"][0]["status"] = "BREAK"
    assert not metadata_valid_for_symbols(info, ("BTCUSDT", "ETHUSDT"))


def test_metadata_validation_rejects_duplicates_and_wrong_contract_fields():
    base = {
        "symbol": "BTCUSDT",
        "status": "TRADING",
        "contractType": "PERPETUAL",
        "quoteAsset": "USDT",
        "pricePrecision": 2,
        "quantityPrecision": 4,
    }
    assert not metadata_valid_for_symbols({"symbols": [base, dict(base)]}, ("BTCUSDT",))
    wrong_contract = dict(base, contractType="CURRENT_QUARTER")
    assert not metadata_valid_for_symbols({"symbols": [wrong_contract]}, ("BTCUSDT",))
    wrong_precision = dict(base, pricePrecision="2")
    assert not metadata_valid_for_symbols({"symbols": [wrong_precision]}, ("BTCUSDT",))
    tradfi = dict(base, symbol="AMZNUSDT", contractType="TRADIFI_PERPETUAL")
    assert metadata_valid_for_symbols({"symbols": [tradfi]}, ("AMZNUSDT",))


def test_remote_position_mode_is_explicit_and_malformed_readback_fails_closed():
    assert position_mode_from_remote_response({"dualSidePosition": True}) == "HEDGE"
    assert position_mode_from_remote_response({"dualSidePosition": False}) == "NETTING"
    with pytest.raises(RuntimeError):
        position_mode_from_remote_response({"dualSidePosition": "true"})
    with pytest.raises(RuntimeError):
        position_mode_from_remote_response({})


def test_parse_symbols_uses_explicit_development_fixture_when_unset(monkeypatch):
    monkeypatch.delenv("LATTICE_TESTNET_SYMBOLS", raising=False)
    assert parse_symbols() == ("BTCUSDT", "ETHUSDT")


def test_parse_symbols_normalizes_and_deduplicates_environment(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_SYMBOLS", " btcusdt, ETHUSDT,btcusdt ")
    assert parse_symbols() == ("BTCUSDT", "ETHUSDT")


def test_parse_entry_quantity_map_and_fill_reasonable_defaults(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_ENTRY_QTY_MAP", "BTCUSDT=0.001, ETHUSDT=0.01")
    assert parse_entry_quantity_map() == {"BTCUSDT": "0.001", "ETHUSDT": "0.01"}
    monkeypatch.delenv("LATTICE_TESTNET_ENTRY_QTY_MAP")
    assert quantities_for_symbols(("BTCUSDT", "ETHUSDT", "SOLUSDT")) == {
        "BTCUSDT": "0.001",
        "ETHUSDT": "0.01",
        "SOLUSDT": "0.001",
    }


def test_invalid_symbol_or_quantity_is_rejected(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_SYMBOLS", "BTCUSDT,,ETHUSDT")
    with pytest.raises(ValueError):
        parse_symbols()

    monkeypatch.setenv("LATTICE_TESTNET_SYMBOLS", "BTCUSDT")
    monkeypatch.setenv("LATTICE_TESTNET_ENTRY_QTY_MAP", "BTCUSDT=0")
    with pytest.raises(ValueError):
        parse_entry_quantity_map()


def test_reconnect_endpoint_is_explicit_and_fail_closed(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_RECONNECT_ENDPOINT", "trading")
    assert reconnect_endpoint() == "binance-futures-trading"
    monkeypatch.setenv("LATTICE_TESTNET_RECONNECT_ENDPOINT", "unknown")
    with pytest.raises(ValueError):
        reconnect_endpoint()


def test_reconnect_count_is_bounded(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_RECONNECT_COUNT", "3")
    assert reconnect_count() == 3
    monkeypatch.setenv("LATTICE_TESTNET_RECONNECT_COUNT", "11")
    with pytest.raises(ValueError):
        reconnect_count()


def test_symbol_specific_no_fill_fixture_stays_far_below_bid(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_NO_FILL_SYMBOLS", "ETHUSDT")
    quote = SimpleNamespace(bid_price=Price.from_str("79050.00"), ask_price=Price.from_str("79052.80"))
    no_fill = entry_price_for_symbol("ETHUSDT", quote)
    assert no_fill.as_decimal() < quote.bid_price.as_decimal() * Decimal("0.96")
    assert str(entry_price_for_symbol("BTCUSDT", quote)) == "79050.00"


def test_inside_spread_entry_price_remains_post_only_one_tick_below_ask(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_INSIDE_SPREAD", "1")
    quote = SimpleNamespace(bid_price=Price.from_str("79050.00"), ask_price=Price.from_str("79052.80"))
    assert str(entry_price(quote)) == "79052.70"


def test_quote_mid_is_reference_price_for_markout(monkeypatch):
    quote = SimpleNamespace(bid_price=Price.from_str("100.00"), ask_price=Price.from_str("100.20"))
    assert entry_mid_price(quote) == 100.10


def test_mid_markout_is_direction_aware():
    assert mid_markout_bps("BUY", 100.0, 101.0) == 100.0
    assert mid_markout_bps("SELL", 100.0, 99.0) == 100.0
    with pytest.raises(ValueError):
        mid_markout_bps("BUY", 0.0, 101.0)


def test_execution_price_deviation_is_separate_from_adverse_selection():
    assert abs(execution_price_deviation_bps("BUY", 100.1, 100.0) - 10.0) < 1e-12
    assert abs(execution_price_deviation_bps("SELL", 99.9, 100.0) - 10.0) < 1e-12
    with pytest.raises(ValueError):
        execution_price_deviation_bps("BUY", 100.0, 0.0)


def test_summarize_markouts_groups_direction_aware_samples():
    result = summarize_markouts([
        {"instrument": "BTC", "side": "BUY", "entry_mid": 100.0, "horizon_mid": 99.0},
        {"instrument": "BTC", "side": "BUY", "entry_mid": 100.0, "horizon_mid": 101.0},
        {"instrument": "ETH", "side": "SELL", "entry_mid": 200.0, "horizon_mid": 198.0},
    ])
    assert result["count"] == 3
    assert result["by_instrument"]["BTC"]["count"] == 2
    assert result["by_instrument"]["BTC"]["mean_bps"] == 0.0
    assert result["by_instrument"]["ETH"]["mean_bps"] == 100.0


def test_markout_sample_validation_fails_closed():
    assert validate_markout_sample({"instrument": "BTC", "side": "BUY", "entry_mid": 100.0, "horizon_mid": 101.0})
    with pytest.raises(ValueError):
        validate_markout_sample({"instrument": "BTC", "side": "BUY", "entry_mid": 0.0, "horizon_mid": 101.0})
    with pytest.raises(ValueError):
        validate_markout_sample({"instrument": "BTC", "side": "HOLD", "entry_mid": 100.0, "horizon_mid": 101.0})


def test_summarize_markouts_rejects_invalid_samples_before_aggregation():
    with pytest.raises(ValueError):
        summarize_markouts([{"instrument": "BTC", "side": "BUY", "entry_mid": 0.0, "horizon_mid": 101.0}])


def test_summarize_markouts_rejects_empty_samples():
    with pytest.raises(ValueError):
        summarize_markouts([])


def test_summarize_markouts_rejects_mixed_validity_without_partial_result():
    with pytest.raises(ValueError):
        summarize_markouts([
            {"instrument": "BTC", "side": "BUY", "entry_mid": 100.0, "horizon_mid": 101.0},
            {"instrument": "ETH", "side": "BUY", "entry_mid": float("nan"), "horizon_mid": 201.0},
        ])


def test_summarize_markouts_with_gate_requires_minimum_samples():
    samples = [{"instrument": "BTC", "side": "BUY", "entry_mid": 100.0, "horizon_mid": 101.0}]
    with pytest.raises(ValueError):
        summarize_markouts_with_gate(samples, min_samples=2)
    assert summarize_markouts_with_gate(samples, min_samples=1)["count"] == 1


def test_summarize_attribution_separates_markout_execution_flatten_and_fees():
    result = summarize_attribution([
        {
            "instrument": "BTC",
            "side": "BUY",
            "entry_mid": 100.0,
            "horizon_mid": 99.0,
            "entry_execution_price": 100.1,
            "flatten_execution_price": 99.2,
            "quantity": 1.0,
            "entry_fee": 0.01,
            "flatten_fee": 0.02,
        }
    ])
    assert result["count"] == 1
    assert result["mean_mid_markout_bps"] == -100.0
    assert result["mean_entry_execution_deviation_bps"] == pytest.approx(10.0)
    assert result["mean_flatten_execution_deviation_bps"] == pytest.approx(20.2020202020202)
    assert result["total_fees"] == 0.03
    assert result["total_realized_net"] == pytest.approx(-0.93)


def test_summarize_attribution_rejects_incomplete_sample():
    with pytest.raises(ValueError):
        summarize_attribution([{"instrument": "BTC", "side": "BUY"}])


def test_execution_fill_fields_extracts_price_quantity_and_fee_without_secrets():
    event = SimpleNamespace(
        last_px=Price.from_str("100.10"),
        last_qty=SimpleNamespace(as_decimal=lambda: Decimal("0.5")),
        commission=SimpleNamespace(as_decimal=lambda: Decimal("0.01")),
    )
    assert execution_fill_fields(event) == {
        "price": 100.1,
        "quantity": 0.5,
        "fee": 0.01,
    }


def test_execution_fill_fields_fails_closed_on_missing_event_fields():
    with pytest.raises(ValueError):
        execution_fill_fields(SimpleNamespace(last_px=Price.from_str("100.10")))


def test_terminal_shutdown_requests_live_node_shutdown_after_strategy_completion():
    calls = []

    class FakeStrategy:
        def shutdown_system(self, reason):
            calls.append(reason)

    request_terminal_shutdown(FakeStrategy(), "all testnet positions flat")

    assert calls == ["all testnet positions flat"]


def test_entry_order_timeout_is_bounded_and_configurable(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES", "250")
    assert entry_order_timeout_quotes() == 250
    monkeypatch.setenv("LATTICE_TESTNET_ENTRY_TIMEOUT_QUOTES", "0")
    with pytest.raises(ValueError):
        entry_order_timeout_quotes()


def test_entry_order_expiry_is_true_only_after_bounded_quote_age():
    assert not entry_order_expired(current_quote_ticks=99, submitted_quote_ticks=0, timeout_quotes=100)
    assert entry_order_expired(current_quote_ticks=100, submitted_quote_ticks=0, timeout_quotes=100)


def test_filled_symbol_is_not_terminal_until_flattened():
    filled = SimpleNamespace(entry_terminal=False, entry_quantity=0.001, tracker=SimpleNamespace(is_flat=lambda: False))
    timed_out = SimpleNamespace(entry_terminal=True, entry_quantity=0.0, tracker=SimpleNamespace(is_flat=lambda: True))
    assert not all_symbol_entries_terminal((filled, timed_out))
    filled.tracker = SimpleNamespace(is_flat=lambda: True)
    assert all_symbol_entries_terminal((filled, timed_out))


def test_flatten_quantity_is_canonical_decimal_not_binary_float_artifact():
    assert format_order_quantity(0.16, "1") == "0.16"
    assert format_order_quantity(0.001, "0.001") == "0.001"
    assert format_order_quantity(1.0000000000000002, "1") == "1"


def test_cli_safe_modes_are_explicit_and_mutually_exclusive():
    assert cli_parser().parse_args(["--preflight-only"]).preflight_only
    assert cli_parser().parse_args(["--cleanup-only"]).cleanup_only
    with pytest.raises(SystemExit):
        cli_parser().parse_args(["--preflight-only", "--cleanup-only"])
