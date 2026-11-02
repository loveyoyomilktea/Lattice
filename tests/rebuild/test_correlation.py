"""Real native correlation contracts; rebuild/registration owned by parent.

Local deterministic prices are fixtures, not venue evidence. No build or mock.
RED recorded: loaded target/release/lattice_py.so; missing NettingCorrelations
export produced the expected assertion failure (1 failed). GREEN requires the
parent's module registration and native rebuild; deliberately not built here.
"""
from decimal import Decimal as D

import pytest
import lattice_py as native


def test_native_export_and_no_identity_fallback():
    assert hasattr(native, "NettingCorrelations"), "native NettingCorrelations export required"
    owner = native.NettingCorrelations(["A", "B"])
    with pytest.raises(ValueError):
        owner.snapshot(1000, 1000)


def feed(owner, start=1, stop=32, names=("A", "B")):
    for second in range(start, stop):
        for i, name in enumerate(names):
            price = D(100 + i) + D((second * (i + 1)) % 7) / 10
            owner.observe(name, str(price), second * 1000 + i)


def test_common_consecutive_returns_and_freshness():
    owner = native.NettingCorrelations(["A", "B"])
    feed(owner, stop=31)
    with pytest.raises(ValueError):
        owner.snapshot(30001, 1000)  # 30 prices = only 29 returns
    feed(owner, start=31)
    snap = owner.snapshot(31001, 1000)
    assert snap["names"] == ["A", "B"]
    assert snap["sample_count"] == 30
    assert snap["timestamp_ms"] == 31000  # conservative oldest real end-bucket quote
    assert snap["checked"] is True
    rows = [[D(v) for v in row] for row in snap["rows"]]
    assert rows[0][0] == rows[1][1] == 1
    assert rows[0][1] == rows[1][0]
    assert -1 <= rows[0][1] <= 1
    # Independent oracle only in the test: verifies log returns, not prices or
    # simple returns, with exactly the same aligned 31-price/30-return window.
    series = []
    for i in range(2):
        prices = [D(100 + i) + D((second * (i + 1)) % 7) / 10
                  for second in range(1, 32)]
        returns = [(b / a).ln() for a, b in zip(prices, prices[1:])]
        mean = sum(returns) / len(returns)
        series.append([r - mean for r in returns])
    x, y = series
    expected = sum(a * b for a, b in zip(x, y)) / (
        sum(a * a for a in x) * sum(b * b for b in y)
    ).sqrt()
    assert abs(rows[0][1] - expected) < D("1e-10")
    with pytest.raises(ValueError):
        owner.snapshot(33000, 1000)
    with pytest.raises(ValueError):
        owner.snapshot(30999, 1000)


def test_first_quote_only_missing_bucket_and_reset():
    owner = native.NettingCorrelations(["A", "B"])
    feed(owner)
    before = owner.snapshot(31001, 1000)
    assert owner.observe("A", "999", 31999) is False
    assert owner.snapshot(31999, 1000)["rows"] == before["rows"]
    owner.observe("A", "101", 32000)
    owner.observe("A", "102", 33000)
    owner.observe("B", "102", 33001)  # missing B at 32: cannot bridge/interpolate
    with pytest.raises(ValueError):
        owner.snapshot(33001, 1000)
    owner.reset(["A", "C"])
    with pytest.raises(ValueError):
        owner.snapshot(33001, 1000)
    with pytest.raises(ValueError):
        owner.observe("B", "100", 34000)
    feed(owner, names=("A", "C"))  # timestamps may restart after epoch reset
    assert owner.snapshot(31001, 1000)["names"] == ["A", "C"]


def test_bounded_twenty_asset_common_window():
    names = [f"S{i}" for i in range(20)]
    owner = native.NettingCorrelations(names)
    # Same nonconstant series gives a well-conditioned rank-one PSD fixture.
    for second in range(1, 402):
        for i, name in enumerate(names):
            owner.observe(name, str(D(100) + D(second % 7) / 10), second * 1000 + i)
    snap = owner.snapshot(401019, 1000)
    assert snap["sample_count"] == 299  # bounded 300 price samples
    assert len(snap["rows"]) == 20
    assert all(len(row) == 20 for row in snap["rows"])
    assert snap["timestamp_ms"] == 401000


def test_validation_and_backward_quotes():
    for names in ([], ["A", "A"], [""]):
        with pytest.raises(ValueError):
            native.NettingCorrelations(names)
    owner = native.NettingCorrelations(["A", "B"])
    for price in ("0", "-1", "NaN", "Infinity"):
        with pytest.raises(ValueError):
            owner.observe("A", price, 1000)
    owner.observe("A", "100", 2000)
    with pytest.raises(ValueError):
        owner.observe("A", "101", 1000)
