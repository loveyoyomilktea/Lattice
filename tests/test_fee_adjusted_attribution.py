import pytest

from scripts.fee_adjusted_attribution import summarize_fee_adjusted_attribution


def _sample(**overrides):
    value = {
        "instrument": "BTCUSDT",
        "horizon": "1s",
        "volatility": "low",
        "inventory": "flat",
        "direction": "BUY",
        "reconnect": False,
        "entry_mid": 100.0,
        "horizon_mid": 99.0,
        "entry_execution_price": 99.9,
        "flatten_execution_price": 99.1,
        "quantity": 2.0,
        "maker_fee": 0.01,
        "flatten_fee": 0.02,
        "funding": -0.03,
    }
    value.update(overrides)
    return value


def test_fee_adjusted_attribution_exposes_layered_components_and_net():
    result = summarize_fee_adjusted_attribution([_sample()])
    group = result["groups"][0]
    assert result["group_by"] == ["instrument", "horizon", "volatility", "inventory", "direction", "reconnect"]
    assert group["count"] == 1
    assert group["maker_entry"]["total_bps"] == pytest.approx(10.0)
    assert group["adverse_selection_markout"]["total_bps"] == pytest.approx(-100.0)
    assert group["entry_execution_deviation"]["total_bps"] == pytest.approx(-10.0)
    assert group["flatten_execution_deviation"]["total_bps"] == pytest.approx(10.101010101)
    assert group["maker_fees"] == pytest.approx(0.01)
    assert group["flatten_fees"] == pytest.approx(0.02)
    assert group["funding"] == pytest.approx(-0.03)
    assert group["realized_net"] == pytest.approx(-1.66)


def test_attribution_stratifies_all_dimensions_without_merging():
    result = summarize_fee_adjusted_attribution([
        _sample(),
        _sample(instrument="ETHUSDT", horizon="5s", volatility="high", inventory="long", direction="SELL", reconnect=True),
    ])
    assert len(result["groups"]) == 2
    assert result["by_group"]["BTCUSDT|1s|low|flat|BUY|false"]["count"] == 1
    assert result["by_group"]["ETHUSDT|5s|high|long|SELL|true"]["count"] == 1


def test_attribution_rejects_missing_or_nonfinite_accounting_fields():
    with pytest.raises(ValueError, match="funding"):
        summarize_fee_adjusted_attribution([_sample(funding=float("nan"))])
    with pytest.raises(ValueError, match="reconnect"):
        summarize_fee_adjusted_attribution([_sample(reconnect=None)])


def test_attribution_is_atomic_on_invalid_sample():
    with pytest.raises(ValueError):
        summarize_fee_adjusted_attribution([_sample(), _sample(quantity=0)])
