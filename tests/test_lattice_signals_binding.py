import math

import pytest

from scripts.nt_rc4_lattice_sandbox_order import compute_sandbox_quote, request_sandbox_shutdown
from scripts.nt_rc4_lattice_sandbox_open_close import sandbox_lifecycle_status
from scripts.nt_rc4_local_multisymbol_unified_quote_fixture import format_price_for_instrument, format_quantity_for_instrument


from lattice_py import build_signal_snapshot, compute_quote_plan_with_signals, compute_signal_quote_plan
from scripts.nt_rc4_quote_receipt import quote_receipt_status
from scripts.nt_rc4_signal_overlay_receipt import compare_queue_direction_quotes, compare_signal_overlay_quotes, compare_signal_overlay_vectors, compare_queue_weight_quote
from scripts.signal_state_store import SignalStateStore
from scripts.nt_rc4_testnet_native_l2_receipt import trade_side_for_quote
from scripts.queue_context import build_queue_context
from scripts.queue_proxy_stats import summarize_queue_proxy
from scripts.runtime_quote_state import RuntimeQuoteStateStore


def _python_normalized_ofi(previous, current):
    previous_bid, previous_bid_size, previous_ask, previous_ask_size = previous[0]
    current_bid, current_bid_size, current_ask, current_ask_size = current[0]
    bid = current_bid_size if current_bid > previous_bid else (
        -previous_bid_size if current_bid < previous_bid else current_bid_size - previous_bid_size
    )
    ask = current_ask_size if current_ask < previous_ask else (
        -previous_ask_size if current_ask > previous_ask else -(current_ask_size - previous_ask_size)
    )
    return max(-1.0, min(1.0, (bid + ask) / (current_bid_size + current_ask_size)))


def _python_queue_pressure(own_ahead, same_side_depth, opposite_depth, recent_trade_qty, same_side_trade):
    clearance = 1.0 - own_ahead / same_side_depth
    direction = 1.0 if same_side_trade else -1.0
    flow = min(1.0, recent_trade_qty / (recent_trade_qty + opposite_depth))
    return max(-1.0, min(1.0, clearance * 0.5 + direction * flow * 0.5))


def _python_realized_volatility(prices):
    returns = [math.log(current / previous) for previous, current in zip(prices, prices[1:])]
    return math.sqrt(sum(value * value for value in returns) / len(returns))


def test_queue_proxy_stats_are_bounded_and_directionally_counted():
    result = summarize_queue_proxy([0.5, -0.25, 0.0, 0.75])
    assert result == {"count": 4, "positive": 2, "negative": 1, "zero": 1, "min": -0.25, "max": 0.75}
    with pytest.raises(ValueError):
        summarize_queue_proxy([1.1])
    with pytest.raises(ValueError):
        summarize_queue_proxy([float("nan")])


    invalid_cases = (
        {"quote_side": "BUY", "own_ahead": 0.0, "bid_size": 1.0, "ask_size": 1.0, "trade_qty": 1.0, "aggressor_side": "HOLD"},
        {"quote_side": "BUY", "own_ahead": 0.0, "bid_size": 0.0, "ask_size": 1.0, "trade_qty": 1.0, "aggressor_side": "SELL"},
        {"quote_side": "BUY", "own_ahead": 2.0, "bid_size": 1.0, "ask_size": 1.0, "trade_qty": 1.0, "aggressor_side": "SELL"},
        {"quote_side": "BUY", "own_ahead": 0.0, "bid_size": 1.0, "ask_size": 1.0, "trade_qty": float("nan"), "aggressor_side": "SELL"},
    )
    for case in invalid_cases:
        with pytest.raises(ValueError):
            build_queue_context(**case)


    buy = build_queue_context("BUY", own_ahead=2.0, bid_size=10.0, ask_size=5.0, trade_qty=1.0, aggressor_side="SELL")
    assert buy == {"own_ahead": 2.0, "same_side_depth": 10.0, "opposite_depth": 5.0, "recent_trade_qty": 1.0, "same_side_trade": True}
    sell = build_queue_context("SELL", own_ahead=1.0, bid_size=4.0, ask_size=8.0, trade_qty=2.0, aggressor_side="BUY")
    assert sell["same_side_depth"] == 8.0
    assert sell["opposite_depth"] == 4.0
    assert sell["same_side_trade"] is True
    with pytest.raises(ValueError):
        build_queue_context("HOLD", own_ahead=1.0, bid_size=1.0, ask_size=1.0, trade_qty=1.0, aggressor_side="BUY")


    assert trade_side_for_quote("BUY", "SELL") is True
    assert trade_side_for_quote("BUY", "BUY") is False
    assert trade_side_for_quote("SELL", "BUY") is True
    assert trade_side_for_quote("SELL", "SELL") is False
    with pytest.raises(ValueError):
        trade_side_for_quote("HOLD", "BUY")


    store = SignalStateStore(("BTC", "ETH"))
    store.update("BTC", 1, ofi=0.5, queue_pressure=0.2, realized_volatility=0.01)
    store.update("ETH", 1, ofi=-0.5, queue_pressure=-0.2, realized_volatility=0.03)
    store.update("BTC", 2, ofi=0.6, queue_pressure=0.3, realized_volatility=0.02)
    assert store.get("BTC").sequence == 2
    assert store.get("BTC").ofi == 0.6
    assert store.get("ETH").sequence == 1
    assert store.get("ETH").ofi == -0.5
    assert store.all_ready()
    with pytest.raises(ValueError, match="non-monotonic"):
        store.update("BTC", 2, ofi=0.0, queue_pressure=0.0, realized_volatility=0.0)


    result = compare_signal_overlay_vectors()
    assert result["status"] == "RESEARCH_RECEIPT"
    assert result["vector_count"] == 3
    assert result["orders_submitted"] == 0
    assert result["execution_client"] is False
    assert result["vectors"][0]["reservation_delta"] > 0.0
    assert result["vectors"][1]["reservation_delta"] < 0.0
    assert result["vectors"][2]["spread_delta"] > 0.0
    assert all(vector["maker_semantics_preserved"] for vector in result["vectors"])


    result = compare_signal_overlay_quotes()
    assert result["status"] == "RESEARCH_RECEIPT"
    assert result["overlay"]["signal_ofi"] != 0.0
    assert result["overlay"]["signal_queue_pressure"] != 0.0
    assert result["overlay"]["reservation_price"] != result["baseline"]["reservation_price"]
    assert result["overlay"]["bid_post_only"] == 1.0
    assert result["overlay"]["ask_post_only"] == 1.0
    assert result["overlay"]["reduce_only"] == 0.0


    assert format_price_for_instrument(20416.81, 2) == "20416.81"
    assert format_price_for_instrument(1.2345, 4) == "1.2345"
    assert format_quantity_for_instrument(0.002, 3) == "0.002"
    assert format_quantity_for_instrument(0.002, 6) == "0.002000"


    result = sandbox_lifecycle_status(
        entry_post_only=True,
        entry_reduce_only=False,
        entry_fills=2,
        entry_quantity=0.002,
        flatten_reduce_only=True,
        flatten_fills=2,
        flatten_quantity=0.002,
        position_opened=1,
        position_closed=1,
        pending_flatten=0.0,
        errors=(),
    )
    assert result == "PASS_LOCAL_SANDBOX"
    assert sandbox_lifecycle_status(
        entry_post_only=False, entry_reduce_only=False, entry_fills=2,
        entry_quantity=0.002, flatten_reduce_only=True, flatten_fills=2,
        flatten_quantity=0.002, position_opened=1, position_closed=1,
        pending_flatten=0.0, errors=(),
    ) == "BLOCKED"


    quote = compute_sandbox_quote(100.0, 101.0, 5.0, 3.0, 7)
    assert quote["source_sequence"] == 7
    assert quote["bid_post_only"] == 1.0
    assert quote["ask_post_only"] == 1.0
    assert quote["reduce_only"] == 0.0
    assert quote["bid_price"] < 101.0
    assert quote["bid_price"] < quote["ask_price"]
    assert abs(quote["bid_price"] / 0.01 - round(quote["bid_price"] / 0.01)) < 1e-12


    calls = []

    class FakeStrategy:
        def shutdown_system(self, reason):
            calls.append(reason)

    request_sandbox_shutdown(FakeStrategy(), "sandbox lifecycle complete")
    assert calls == ["sandbox lifecycle complete"]


    good = {"quotes": 1, "signals": 1, "quote_errors": 0, "signal_errors": 0, "non_passive": 0}
    assert quote_receipt_status({"BTC": good}, 0, 0) == "PASS_RECEIPT_ONLY"
    assert quote_receipt_status({"BTC": good, "ETH": {**good, "quotes": 0}}, 0, 0) == "BLOCKED"
    assert quote_receipt_status({"BTC": good}, 1, 0) == "BLOCKED"
    assert quote_receipt_status({"BTC": {**good, "signal_errors": 1}}, 0, 0) == "BLOCKED"


def test_queue_direction_overlay_matches_reservation_direction():
    result = compare_queue_direction_quotes()
    assert result["status"] == "RESEARCH_RECEIPT"
    assert result["positive"]["queue_pressure"] > 0.0
    assert result["positive"]["reservation_delta"] > 0.0
    assert result["negative"]["queue_pressure"] < 0.0
    assert result["negative"]["reservation_delta"] < 0.0
    assert result["orders_submitted"] == 0


    result = compare_queue_weight_quote()
    assert result["status"] == "RESEARCH_RECEIPT"
    assert result["default"]["reservation_price"] == result["zero_weight"]["reservation_price"]
    assert result["enabled"]["reservation_price"] != result["default"]["reservation_price"]
    assert result["enabled"]["spread"] == result["default"]["spread"]
    assert result["enabled"]["reduce_only"] == 0.0
    assert result["orders_submitted"] == 0


    result = compute_signal_quote_plan(
        "BTCUSDT.BINANCE",
        [(100.0, 5.0, 101.0, 3.0)],
        7,
        2_000,
        [100.0, 101.0],
        2_500,
        1_000,
        None,
        None,
        None,
        None,
        None,
        None,
        0.0,
        100.6,
        1.0,
        0.1,
        1.0,
        0.2,
        1.0,
        0.0002,
        0.01,
        0.001,
        0.2,
        0.0,
        0.0,
        0.0,
    )
    assert result["source_sequence"] == 7
    assert result["signal_sequence"] == 7
    assert result["bid_post_only"] == 1.0
    assert result["signal_ofi"] == 0.0
    assert result["signal_queue_pressure"] == 0.0
    assert result["signal_realized_volatility"] > 0.0


def test_unified_signal_quote_boundary_forwards_nonzero_ofi_and_queue_into_overlay():
    common = [
        "BTCUSDT.BINANCE",
        [(100.0, 5.0, 101.0, 3.0)],
        7,
        2_000,
        [100.0, 101.0],
        2_500,
        1_000,
        [(100.0, 2.0, 101.0, 4.0)],
        2.0,
        10.0,
        5.0,
        1.0,
        True,
        0.0,
        100.6,
        1.0,
        0.1,
        1.0,
        0.2,
        1.0,
        0.0002,
        0.01,
        0.001,
    ]
    result = compute_signal_quote_plan(*common, 0.0, 0.001, 0.001, 0.0)
    baseline = compute_signal_quote_plan(*common, 0.0, 0.0, 0.0, 0.0)
    assert result["signal_ofi"] != 0.0
    assert -1.0 <= result["signal_ofi"] <= 1.0
    assert result["signal_queue_pressure"] != 0.0
    assert result["signal_realized_volatility"] > 0.0
    assert result["reservation_price"] != baseline["reservation_price"]
    assert result["spread"] == baseline["spread"]


def test_build_signal_snapshot_exposes_optional_ofi_and_queue_signals():
    result = build_signal_snapshot(
        [(100.0, 5.0, 101.0, 3.0)], 2, 2_000, [100.0, 101.0], 2_500, 1_000,
        [(100.0, 2.0, 101.0, 4.0)],
        2.0, 10.0, 5.0, 1.0, True,
    )
    assert result["ofi"] > 0.0
    assert result["queue_pressure"] > 0.0


def test_build_signal_snapshot_exposes_gated_signal_vector():
    result = build_signal_snapshot(
        [(100.0, 5.0, 101.0, 3.0), (99.0, 1.0, 102.0, 1.0)],
        2, 2_000, [100.0, 101.0], 2_500, 1_000,
        None, None, None, None, None, None,
    )
    assert result["sequence"] == 2
    assert result["obi"] > 0.0
    assert result["realized_volatility"] > 0.0


def test_build_signal_snapshot_rejects_stale_data():
    with pytest.raises(ValueError, match="InvalidSequence"):
        build_signal_snapshot(
            [(100.0, 5.0, 101.0, 3.0)], 2, 2_000, [100.0, 101.0], 3_001, 1_000,
            None, None, None, None, None, None,
        )


def test_quote_plan_combines_a_s_baseline_with_explicit_signal_overlay():
    result = compute_quote_plan_with_signals(
        "BTCUSDT.BINANCE", 100.0, 101.0, 5.0, 3.0, 100.6, 0.2, 7,
        0.0, 100.6, 1.0, 1.0, 0.1, 0.2, 1.0, 0.0002, 0.01, 0.001,
        0.2, 0.0, 0.0, 0.0,
    )
    assert result["source_sequence"] == 7
    assert result["bid_post_only"] == 1.0
    assert result["ask_post_only"] == 1.0
    assert result["reduce_only"] == 0.0
    assert result["reservation_price"] != 100.6


def test_python_reference_matches_rust_signal_contributions_exactly():
    current = [(100.0, 8.0, 101.0, 4.0)]
    previous = [(100.0, 5.0, 101.0, 6.0)]
    prices = [100.0, 101.0, 99.0]
    result = build_signal_snapshot(
        current, 9, 2_000, prices, 2_500, 1_000, previous,
        2.0, 10.0, 5.0, 1.0, True,
    )
    assert result["ofi"] == pytest.approx(_python_normalized_ofi(previous, current), abs=1e-15)
    assert result["queue_pressure"] == pytest.approx(
        _python_queue_pressure(2.0, 10.0, 5.0, 1.0, True), abs=1e-15,
    )
    assert result["realized_volatility"] == pytest.approx(
        _python_realized_volatility(prices), abs=1e-15,
    )


def test_runtime_quote_state_isolated_and_lifecycle_safe():
    store = RuntimeQuoteStateStore(("BTC", "ETH"))
    btc = store.for_instrument("BTC")
    eth = store.for_instrument("ETH")
    btc.record_signal(1, ofi=0.1, queue_pressure=0.2, realized_volatility=0.01)
    btc.record_queue_context({"own_ahead": 0.0, "same_side_depth": 2.0, "opposite_depth": 1.0})
    btc.record_quote(1, bid_price=99.0, ask_price=101.0)
    btc.adopt_order("BTC-BUY-1")
    btc.mark_order_pending("BTC-BUY-1")
    btc.mark_order_terminal("BTC-BUY-1")
    assert btc.snapshot()["active_order_id"] is None
    assert btc.snapshot()["last_quote_sequence"] == 1
    assert eth.snapshot()["last_signal_sequence"] is None
    with pytest.raises(ValueError, match="non-monotonic"):
        btc.record_signal(1, ofi=0.0, queue_pressure=0.0, realized_volatility=0.0)
    with pytest.raises(ValueError, match="signal sequence"):
        btc.record_quote(2, bid_price=99.0, ask_price=101.0)
    with pytest.raises(ValueError, match="unknown instrument"):
        store.for_instrument("SOL")
