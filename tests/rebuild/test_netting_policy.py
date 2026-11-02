"""Binding contract. Run loaded RED once; rebuild is coordinated by the parent.

Native tests require the rebuilt extension; source gates are runnable before it.
"""
from decimal import Decimal as D
from pathlib import Path
import importlib

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "crates/lattice-py/src/netting_policy.rs"
EXPORTS = ("netting_quantity", "netting_allocations", "netting_portfolio_risk", "netting_check_order")


def native():
    return importlib.import_module("lattice_py")


def quantity(**changes):
    args = dict(q="0", mid="100", allocation="1000", occupied="0",
                q_eff="0", raw_z_obi="0", raw_z_ofi="0",
                predicted_direction="0", size_boost="1", vpin_scale="1",
                strong_pause=False, all_cancel=False,
                min_notional="5", baseline=["20"] * 3,
                prices_bid=["100"] * 3, prices_ask=["100"] * 3,
                weights=["1"] * 3, step="0.01", min_quantity="0.01")
    args.update(changes)
    return native().netting_quantity(**args)


def risk(**changes):
    args = dict(names=["A", "B"], positions=["10", "-10"], vols=["1", "1"],
                rows=[["1", "1"], ["1", "1"]], sample_count=2,
                ts=100, now=100, max_age=0, buy_pending=["0", "0"],
                sell_pending=["0", "0"], equity="1000", gross_fraction="1",
                net_fraction="1", delta_fraction="1", risk_fraction="1",
                allocations=["500", "500"])
    args.update(changes)
    return native().netting_portfolio_risk(**args)


def test_loaded_exports():
    module = native()
    for name in EXPORTS:
        assert callable(getattr(module, name, None)), f"missing rebuilt export: {name}"


def test_native_neutral_and_shared_floor():
    result = quantity()
    assert list(map(D, result["buy_budgets"])) == [D("20")] * 3
    assert [D(x["quantity"]) for x in result["buy_levels"]] == [D("0.2")] * 3
    result = quantity(q="0.5", q_eff="5", raw_z_obi="2",
                      predicted_direction="-1", occupied="950")
    assert D(result["raw_scale"]) == D("0.25")
    assert D(result["min_scale"]) == D("0.25")
    assert D(result["k"]) == D("0.25")
    assert list(map(D, result["buy_budgets"])) == [D("5")] * 3
    assert list(map(D, result["sell_budgets"])) == [D("7.5")] * 3


@pytest.mark.parametrize("weights", [["1", "9"], ["10", "90"]])
def test_native_unequal_baseline_preserves_inventory_level_caps(weights):
    result = quantity(baseline=["10", "90"], weights=weights,
                      prices_bid=["100", "100"], prices_ask=["100", "100"],
                      allocation="10000", occupied="9000")
    assert D(result["utilization"]) == D("0.9")
    assert D(result["k"]) == D("0.5")
    for side in ("buy", "sell"):
        assert list(map(D, result[f"{side}_budgets"])) == [D("5"), D("45")]
        assert [D(level["notional"]) for level in result[f"{side}_levels"]] == [D("5"), D("45")]
    # The original 980/1000 fixture cannot fit both 50-notional sides.
    blocked = quantity(baseline=["10", "90"], weights=weights,
                       prices_bid=["100"] * 2, prices_ask=["100"] * 2,
                       occupied="980")
    assert blocked["intent"] == "AllocationCritical"
    assert blocked["buy_levels"] == blocked["sell_levels"] == []


@pytest.mark.parametrize("q_eff,direction,strong,weak", [
    ("5", "-1", "buy", "sell"), ("-5", "1", "sell", "buy"),
])
def test_native_consistent_weak_boost_keeps_strong_baseline(q_eff, direction, strong, weak):
    result = quantity(q_eff=q_eff, raw_z_ofi="2", predicted_direction=direction)
    assert list(map(D, result[f"{strong}_budgets"])) == [D("20")] * 3
    assert list(map(D, result[f"{weak}_budgets"])) == [D("30")] * 3
    inconsistent = quantity(q_eff=q_eff, raw_z_ofi="2", predicted_direction="0")
    assert list(map(D, inconsistent[f"{weak}_budgets"])) == [D("20")] * 3


@pytest.mark.parametrize("q,blocked,enabled", [("1", "buy", "sell"), ("-1", "sell", "buy")])
def test_native_vpin_pause_uses_raw_inventory(q, blocked, enabled):
    result = quantity(q=q, q_eff=str(-D(q)), strong_pause=True, vpin_scale="0.5")
    assert result[f"{blocked}_status"] == "DisabledHardInventory"
    assert result[f"{blocked}_levels"] == []
    assert list(map(D, result[f"{enabled}_budgets"])) == [D("10")] * 3
    cancelled = quantity(q=q, all_cancel=True)
    assert cancelled["intent"] == "CancelAll"
    assert cancelled["buy_levels"] == cancelled["sell_levels"] == []


@pytest.mark.parametrize("baseline,weights", [(["10", "90"], ["1", "1"]),
                                            (["20", "20"], ["1", "3"])])
def test_native_rejects_weights_contradicting_authoritative_baseline(baseline, weights):
    with pytest.raises(ValueError, match="proportional"):
        quantity(baseline=baseline, weights=weights,
                 prices_bid=["100", "100"], prices_ask=["100", "100"])


def test_source_preserves_explicit_native_budgets():
    text = SOURCE.read_text()
    assert "maker_ladder::build_ladder_with_budgets(" in text
    assert "maker_ladder::validate_baseline_weights(" in text
    assert "budgets.iter().try_fold" not in text


def test_native_disabled_and_critical_are_not_orders():
    result = quantity(q="7", q_eff="-5")
    assert result["buy_status"] == "DisabledHardInventory"
    assert result["intent"] == "ReduceOnlyAsk"
    assert result["buy_levels"] == []
    assert result["sell_levels"]
    result = quantity(occupied="1000")
    assert result["intent"] == "AllocationCritical"
    assert result["buy_levels"] == result["sell_levels"] == []


def test_native_floor_failure_has_decision_and_level_context():
    with pytest.raises(ValueError, match="(?s)q=.*BelowMinimum.*price"):
        quantity(baseline=["5"] * 3, prices_bid=["101"] * 3)


@pytest.mark.parametrize("changes", [{"q": "nan"}, {"weights": ["1"]},
                                     {"step": "0"}, {"prices_ask": ["0"] * 3}])
def test_native_quantity_rejects_invalid_input(changes):
    with pytest.raises(ValueError):
        quantity(**changes)


def test_native_inverse_volatility():
    assert list(map(D, native().netting_allocations("300", ["1", "2"]))) == [D("200"), D("100")]


@pytest.mark.parametrize("capital,sigmas", [("0", ["1"]), ("100", ["0"]),
                                          ("100", ["-1"]), ("100", []), ("nan", ["1"])])
def test_native_allocation_requires_positive_inputs(capital, sigmas):
    with pytest.raises(ValueError):
        native().netting_allocations(capital, sigmas)


@pytest.mark.parametrize("positions,buy,sell,gross,net", [
    (["100", "0"], ["0", "0"], ["100", "0"], "100", "100"),
    (["-100", "0"], ["100", "0"], ["0", "0"], "100", "100"),
    (["100", "-100"], ["0", "100"], ["100", "0"], "200", "100"),
    (["100", "-80"], ["20", "10"], ["30", "40"], "240", "50"),
    (["0", "0"], ["25", "10"], ["5", "40"], "65", "45"),
    (["10", "-10"], ["0", "0"], ["0", "0"], "20", "0"),
])
def test_native_exact_pending_exposure_endpoints(positions, buy, sell, gross, net):
    result = risk(positions=positions, buy_pending=buy, sell_pending=sell)
    for key, expected in (("gross_exposure_upper_bound", gross),
                          ("net_exposure_upper_bound", net)):
        assert isinstance(result[key], str)
        assert D(result[key]) == D(expected)


def test_source_exposure_bounds_are_native_owned():
    text = SOURCE.read_text()
    owner = (ROOT / "vendor/market-maker-rs/src/risk/portfolio.rs").read_text()
    assert "pub fn checked_exposure_bounds(" in owner
    assert ".checked_exposure_bounds(" in text
    assert '"gross_exposure_upper_bound"' in text
    assert '"net_exposure_upper_bound"' in text


def test_native_signed_hedge_and_pending_bound():
    result = risk(buy_pending=["1", "0"])
    assert D(result["variance"]) == D("0")
    assert D(result["volatility"]) == D("0")
    assert D(result["pending_volatility_upper_bound"]) >= D("21")


@pytest.mark.parametrize("changes", [
    {"now": 101}, {"ts": 101}, {"sample_count": 1}, {"vols": ["0", "1"]},
    {"names": ["A", "A"]}, {"positions": ["1"]},
    {"rows": [["1", "0"], ["1", "1"]]}, {"buy_pending": ["-1", "0"]},
    {"rows": [["1", "2"], ["2", "1"]]},
    {"equity": "0"}, {"gross_fraction": "-1"}, {"net_fraction": "-1"},
    {"delta_fraction": "-1"}, {"risk_fraction": "-1"},
    {"allocations": ["500"]}, {"allocations": ["-1", "500"]},
])
def test_native_risk_fails_closed(changes):
    with pytest.raises(ValueError):
        risk(**changes)


@pytest.mark.parametrize("changes", [
    {"gross_fraction": "0.019"}, {"delta_fraction": "0.019"},
    {"net_fraction": "0", "buy_pending": ["1", "0"]},
    {"risk_fraction": "0.019"}, {"allocations": ["9", "500"]},
])
def test_native_portfolio_budget_limits_deny_without_losing_bounds(changes):
    assert risk()["admitted"] is True
    result = risk(**changes)
    assert result["admitted"] is False
    assert D(result["gross_exposure_upper_bound"]) >= D("20")


def test_native_per_order_limit_owner():
    check = native().netting_check_order
    assert check("100", "10000", "0.5", "50", "10", "100") is True
    assert check("100", "10000", "0.5", "95", "10", "100") is False
    with pytest.raises(ValueError, match="overflow"):
        check("100", "10000", "0.5", "79228162514264337593543950335", "1", "100")
    with pytest.raises(ValueError):
        check("100", "10000", "0.5", "0", "1", "0")


def test_source_uses_actual_native_owners_not_binding_math():
    text = SOURCE.read_text()
    for token in ("maker_inventory", "maker_ladder", "decide(", "build_ladder_with_budgets(",
                  "inverse_volatility_allocations_checked", "from_checked_snapshot",
                  "checked_portfolio_variance", "checked_portfolio_volatility",
                  "checked_pending_volatility_upper_bound", ".check_order(", "parse::<Decimal>"):
        assert token in text
    for forbidden in ("f64", "f32", "#[pyclass", "decimal_sqrt", ".checked_mul(", ".checked_div("):
        assert forbidden not in text
