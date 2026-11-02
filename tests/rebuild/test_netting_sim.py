"""Thin attribution binding: loaded RED first; source checks until parent rebuilds."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "crates/lattice-py/src/netting_sim.rs"


def native():
    spec = importlib.util.spec_from_file_location("lattice_py", ROOT / "target/release/lattice_py.so")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_loaded_export():
    assert callable(getattr(native(), "NettingAttribution", None)), "missing rebuilt export: NettingAttribution"


def fill(owner, **changes):
    args = dict(instrument_id="BTC", trade_id="nt-trade-001", last_px="99.0000",
                last_qty="0.0100", order_side="BUY", commission="0.00001200",
                currency="USDT", ts_event=1_000_000_001, role="MAKER_ENTRY")
    args.update(changes)
    return owner.on_fill(**args)


def test_native_raw_fields_are_exact_and_separate_from_sim():
    owner = native().NettingAttribution()
    quote = owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    assert quote["midpoint"] == 100.0
    raw = fill(owner)
    assert raw == dict(source="NT", instrument_id="BTC", trade_id="nt-trade-001",
                       last_px="99.0000", last_qty="0.0100", order_side="BUY",
                       commission="0.00001200", currency="USDT",
                       ts_event=1_000_000_001, role="MAKER_ENTRY", liquidity_side=None)
    owner.on_quote("BTC", 100.0, 102.0, 2_000_000_002)
    result = owner.snapshot()
    assert result["native_sim"]["source"] == "SIM"
    assert result["native_sim"]["markout_sample_counts"][0] == 1
    assert result["native_sim"]["markout_values"][0] is not None
    assert result["nt_raw"] == [raw]
    assert result["fill_updates"] == 1
    assert "commission" not in result["native_sim"]
    assert owner.snapshot(False)["nt_raw"] == []


@pytest.mark.parametrize("changes", [{"last_px": "NaN"}, {"last_qty": "0"},
                                     {"order_side": "UNKNOWN"}, {"trade_id": ""}])
def test_native_invalid_fill_does_not_create_raw_observation(changes):
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    with pytest.raises(ValueError):
        fill(owner, **changes)
    assert owner.snapshot()["nt_raw"] == []


def test_native_fill_requires_real_quote():
    with pytest.raises(ValueError):
        fill(native().NettingAttribution())


@pytest.mark.parametrize("changes", [{}, {"last_px": "98.0000", "ts_event": 1_000_000_002}])
def test_native_duplicate_identity_rejected_before_attribution(changes):
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    fill(owner)
    before = owner.snapshot()
    with pytest.raises(ValueError, match="duplicate"):
        fill(owner, **changes)
    assert owner.snapshot() == before
    assert owner.snapshot()["fill_updates"] == 1


def test_native_duplicate_window_stays_bounded_after_eviction():
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    for index in range(5_001):
        fill(owner, trade_id=f"nt-{index}", ts_event=1_000_000_001 + index)
    before = owner.snapshot()
    assert len(before["nt_raw"]) == 5_000
    assert before["nt_raw"][0]["trade_id"] == "nt-1"
    assert before["nt_raw"][-1]["trade_id"] == "nt-5000"
    for trade_id in ("nt-1", "nt-5000"):
        with pytest.raises(ValueError, match="duplicate"):
            fill(owner, trade_id=trade_id, ts_event=1_000_010_000)
    assert owner.snapshot() == before
    # Evicted nt-0 is deliberately not promised duplicate protection: NT owns
    # callback uniqueness, and this observer must not grow an execution ledger.


def test_native_distinct_trade_ids_at_same_timestamp_are_not_duplicates():
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    fill(owner)
    fill(owner, trade_id="nt-trade-002")
    assert [raw["trade_id"] for raw in owner.snapshot()["nt_raw"]] == [
        "nt-trade-001", "nt-trade-002"]
    assert owner.snapshot()["fill_updates"] == 2


def test_native_trade_identity_is_scoped_to_instrument():
    owner = native().NettingAttribution()
    for instrument in ("BTC", "ETH"):
        owner.on_quote(instrument, 99.0, 101.0, 1_000_000_000)
        fill(owner, instrument_id=instrument)
    assert owner.snapshot()["fill_updates"] == 2


@pytest.mark.parametrize("liquidity_side", ["MAKER", "TAKER", "NO_LIQUIDITY_SIDE"])
def test_native_raw_liquidity_side_is_not_semantic_role(liquidity_side):
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    raw = fill(owner, liquidity_side=liquidity_side)
    assert raw["liquidity_side"] == liquidity_side
    assert raw["role"] == "MAKER_ENTRY"
    assert owner.snapshot()["nt_raw"] == [raw]


@pytest.mark.parametrize("liquidity_side", ["", "maker", "UNKNOWN", "NO_LIQUIDITY"])
def test_native_invalid_liquidity_side_does_not_mutate(liquidity_side):
    owner = native().NettingAttribution()
    owner.on_quote("BTC", 99.0, 101.0, 1_000_000_000)
    before = owner.snapshot()
    with pytest.raises(ValueError, match="liquidity_side"):
        fill(owner, liquidity_side=liquidity_side)
    assert owner.snapshot() == before
    fill(owner, liquidity_side="MAKER")  # Rejection must not consume the identity.


def test_source_duplicate_guard_reuses_bounded_raw_window():
    source = SOURCE.read_text()
    guard = source.index("self.nt_raw.iter().any(")
    projection = source.index("self.inner\n            .on_fill(")
    assert guard < projection
    assert "observation.instrument_id == instrument_id" in source
    assert "observation.trade_id == trade_id" in source
    assert "HashSet" not in source
    assert "RECENT_OBSERVATIONS: usize = 5_000" in source
    assert "liquidity_side=None" in source
    assert 'dict.set_item("liquidity_side", &self.liquidity_side)?' in source
    assert 'Some("MAKER" | "TAKER" | "NO_LIQUIDITY_SIDE")' in source


def test_source_delegates_without_trading_or_signal_authority():
    source = SOURCE.read_text()
    assert "SimAttributionBridge::new()" in source
    assert ".on_quote(" in source and ".on_fill(" in source
    assert ".snapshot_summary()" in source
    assert 'module.add_class::<NettingAttribution>()?' in source
    assert "VecDeque" in source and "pop_front()" in source
    for field in ("markout_values", "markout_sample_counts", "adverse_selection", "spread_capture",
                  "trade_id", "last_px", "last_qty", "commission", "currency", "ts_event", "order_side"):
        assert f'"{field}"' in source
    for forbidden in ("PyLiveSignals", "on_fill_with_signal", "observe_market_signal",
                      "decision_id", "gamma", "synthetic", "submit_order", "MatchingEngine"):
        assert forbidden not in source
