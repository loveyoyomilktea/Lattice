"""Native NETTING contracts; local fixtures, never venue evidence.

Run after parent registration/rebuild with PYTHONPATH=target/release.
RED before implementation: loaded lattice_py, missing NettingModel export (1 failed).
No native build is performed by this test module.
"""
from decimal import Decimal, localcontext
import pytest
import lattice_py as native

D = Decimal
PRIOR = "APPROVED_PRIOR_UNCALIBRATED_BORROWED"


def quote(model, mid="100", q="0", now=1000, bids=None, asks=None):
    mid = D(mid)
    model.observe_price(str(mid), now)
    return model.quote(str(mid), q,
                       bids or [(str(mid - 1), "1")],
                       asks or [(str(mid + 1), "1")], now)


def warm(model, q="0"):
    for now, mid in [(1000, "100"), (2000, "100.01"), (3000, "99.99")]:
        result = quote(model, mid, q, now)
    return result


def test_identified_fill_duplicate_epoch_and_window_contract():
    model = native.NettingModel("BTCUSDT", membership_epoch=7)
    assert model.membership_epoch == 7
    assert not model.record_fill("100", "99", 1000, 2000,
                                 event_id="raw-fill-1", accepted_epoch=7)
    before = quote(model, now=2000)
    with pytest.raises(ValueError, match="DUPLICATE_FILL_EVENT"):
        model.record_fill("100", "99", 1000, 2000,
                          event_id="raw-fill-1", accepted_epoch=7)
    assert quote(model, now=2000) == before
    with pytest.raises(ValueError, match="MEMBERSHIP_EPOCH_MISMATCH"):
        model.record_fill("100", "99", 2000, 3000,
                          event_id="raw-fill-2", accepted_epoch=6)
    for event_id, epoch in [("", 7), ("raw-fill-2", None), (None, 7)]:
        with pytest.raises(ValueError, match="FILL_IDENTITY_REQUIRED"):
            model.record_fill("100", "99", 2000, 3000,
                              event_id=event_id, accepted_epoch=epoch)
    assert quote(model, now=3000)["kappa_sample_count"] == 1
    # Identity is attached to the original observation, not an immortal ledger.
    assert not model.record_fill("100", "99", 302000, 303000,
                                 event_id="raw-fill-1", accepted_epoch=7)
    assert quote(model, now=303000)["kappa_sample_count"] == 1
    legacy = native.NettingModel("LEGACY")
    assert legacy.membership_epoch == 0
    assert not legacy.record_fill("100", "99", 1000, 2000)
    assert not legacy.record_fill("100", "99", 2000, 3000,
                                  event_id="epoch-zero", accepted_epoch=0)


def test_identified_duplicate_does_not_advance_fit_or_ewma():
    model = native.NettingModel("FIT-IDENTITY", membership_epoch=1)
    times = [1221, 1492, 1822, 2226, 2718, 3320]
    for i in range(30):
        bps = D(i % 6 + 1) / 5
        fill = 100000 + i * 1000
        price = str(100 * (1 - bps / 10000))
        fitted = model.record_fill("100", price, fill - times[i % 6], fill,
                                   event_id=f"fill-{i}", accepted_epoch=1)
    assert fitted
    before = quote(model, now=fill)
    for replay in range(3):
        with pytest.raises(ValueError, match="DUPLICATE_FILL_EVENT"):
            model.record_fill("100", price, fill - times[5], fill,
                              event_id="fill-29", accepted_epoch=1)
        assert quote(model, now=fill) == before
    # Replay of an older retained event is still a named duplicate, not a refit.
    with pytest.raises(ValueError, match="DUPLICATE_FILL_EVENT"):
        model.record_fill("100", "99", 98000, 100000,
                          event_id="fill-0", accepted_epoch=1)
    assert quote(model, now=fill) == before


def test_identified_capacity_is_bounded_and_cleanup_releases_identity():
    model = native.NettingModel("CAPACITY", membership_epoch=1)
    for i in range(10000):
        assert not model.record_fill("100", "99", 1000, 2000,
                                     event_id=f"fill-{i}", accepted_epoch=1)
    with pytest.raises(ValueError, match="DUPLICATE_FILL_EVENT"):
        model.record_fill("100", "99", 1000, 2000,
                          event_id="fill-0", accepted_epoch=1)
    with pytest.raises(ValueError, match="capacity"):
        model.record_fill("100", "99", 1000, 2000,
                          event_id="overflow", accepted_epoch=1)
    assert quote(model, now=2000)["kappa_sample_count"] == 10000
    assert not model.record_fill("100", "99", 302000, 303000,
                                 event_id="fill-0", accepted_epoch=1)
    assert quote(model, now=303000)["kappa_sample_count"] == 1


def test_export_and_pending_without_synthetic_volatility():
    assert hasattr(native, "NettingModel"), "native NettingModel export is required"
    model = native.NettingModel("BTCUSDT")
    result = quote(model)
    assert result["status"] == "PENDING_VOLATILITY"
    assert result["sample_count"] == 1
    assert result["r"] is None
    assert result["volatility"] is None
    assert result["prior_source"] == PRIOR
    assert result["prior_as_of_ms"] is None
    assert result["prior_quality"] == "UNCALIBRATED"
    assert D(result["gamma"]) == D("0.5")
    assert D(result["kappa"]) == D("10000")
    assert result["horizon_ms"] == 3600000
    assert result["window_ms"] == 5000
    assert result["q"] == "0"


def test_real_second_buckets_gap_reset_and_bounded_window():
    model = native.NettingModel("BTCUSDT")
    quote(model, now=1001)
    same = quote(model, "100.01", now=1999)
    assert same["sample_count"] == 1
    assert same["volatility_as_of_ms"] == 1001
    second = quote(model, "100.02", now=2000)
    assert second["status"] == "PENDING_VOLATILITY"
    assert second["sample_count"] == 2
    gap = quote(model, "100.03", now=4000)
    assert gap["sample_count"] == 1
    assert gap["r"] is None
    for second in range(5, 20):
        result = quote(model, str(D(100) + D(second % 3) / 10000), now=second * 1000)
    assert result["sample_count"] == 6


def test_actual_mmrs_glft_normalized_formula_and_signed_inventory():
    model = native.NettingModel("BTCUSDT")
    result = warm(model, "0.25")
    assert result["status"] == "READY"
    assert result["volatility_source"] == "MMRS_SIMPLE_LOG_RETURN_REAL_1S_BUCKETS"
    assert result["volatility_quality"] == "VALID"
    assert result["q"] == "0.25"
    assert result["kappa_source"] == PRIOR
    assert result["kappa_sample_count"] == 0
    assert result["kappa_fit_gap"] == "NO_ACCEPTED_TO_FILL_OBSERVATIONS"
    with localcontext() as ctx:
        ctx.prec = 40
        returns = [(D("100.01") / 100).ln(), (D("99.99") / D("100.01")).ln()]
        mean = sum(returns) / 2
        annual_variance = sum((r - mean) ** 2 for r in returns) * 31536000
        sigma = annual_variance.sqrt()
        risk = D("0.5") * annual_variance * D(3600) / 31536000
        expected_r = D("99.99") * (1 - D("0.25") * risk)
        width = risk + 4 * (1 + D("0.5") / 10000).ln()
        assert abs(D(result["volatility"]) - sigma) < D("1e-9")
        assert abs(D(result["r"]) - expected_r) < D("1e-9")
        # MMRS final composer floors each half at 2.5 bps, not a second center.
        expected_half = max(width / 2, D("0.00015"), D("0.00025")) * D("99.99")
        assert abs(D(result["delta_bid_abs"]) - expected_half) < D("1e-9")
    assert result["delta_bid_abs"] == result["delta_ask_abs"]
    negative = quote(model, "99.99", "-0.25", 3000)
    assert D(result["r"]) < D("99.99") < D(negative["r"])
    for key in ("r", "delta_bid_abs", "delta_ask_abs", "volatility", "q", "gamma", "kappa"):
        assert isinstance(result[key], str)


def test_zero_observed_variance_never_invents_sigma():
    model = native.NettingModel("FLAT")
    for now in (1000, 2000, 3000):
        result = quote(model, now=now)
    assert result["status"] == "PENDING_VOLATILITY"
    assert result["volatility_quality"] == "ZERO_OBSERVED_VARIANCE"
    assert D(result["volatility"]) == 0
    assert result["r"] is None


def test_native_trade_aggressor_flow_expiry_and_vpin():
    model = native.NettingModel("BUY", "1", 2)
    warm(model)
    model.trade("100", "2", False, 3000)  # buyer taker
    buy = quote(model, "99.99", now=3000)
    assert D(buy["flow_imbalance"]) == 1
    assert D(buy["vpin"]) == 1
    assert buy["vpin_completed_buckets"] == 2
    assert buy["delta_ask_abs"] == buy["delta_bid_abs"]  # both floor-bound
    assert buy["r"] == quote(model, "99.99", now=3000)["r"]
    sell_model = native.NettingModel("SELL", "1", 2)
    warm(sell_model)
    sell_model.trade("100", "2", True, 3000)  # buyer maker, seller taker
    sell = quote(sell_model, "99.99", now=3000)
    assert D(sell["flow_imbalance"]) == -1
    assert sell["delta_bid_abs"] == sell["delta_ask_abs"]
    assert sell["r"] == buy["r"]  # flow must not introduce a second fair value
    expired = quote(model, now=8001)
    assert expired["flow_sample_count"] == 0
    assert D(expired["flow_imbalance"]) == 0
    assert expired["kappa_sample_count"] == 0  # market trades are not order fills


def test_per_instrument_state_and_depth_imbalance():
    model = native.NettingModel("BTCUSDT")
    warm(model)
    result = quote(model, "99.99", now=3000,
                   bids=[("99", "10")], asks=[("101", "1")])
    assert D(result["orderbook_imbalance"]) == D(9) / 11
    assert result["delta_ask_abs"] == result["delta_bid_abs"]  # floor-bound
    neutral = quote(model, "99.99", now=3000)
    assert result["r"] == neutral["r"]  # depth cannot replace GLFT's center
    separate = quote(native.NettingModel("ETHUSDT"))
    assert separate["sample_count"] == 1
    assert separate["flow_sample_count"] == 0
    assert separate["vpin"] is None


def test_actual_accepted_to_fill_native_fit_and_stale_prior():
    model = native.NettingModel("BTCUSDT")
    times_to_fill = [1221, 1492, 1822, 2226, 2718, 3320]
    for i in range(30):
        bps = D(i % 6 + 1) / 5
        fill_ms = 100000 + i * 1000
        accepted = fill_ms - times_to_fill[i % 6]
        price = 100 * (1 - bps / 10000)
        accepted_fit = model.record_fill("100", str(price), accepted, fill_ms)
        if i < 29:
            assert not accepted_fit
    assert accepted_fit
    fit = quote(model, now=fill_ms)
    assert fit["kappa_source"] == "MMRS_ORDER_INTENSITY_FIT"
    assert fit["kappa_quality"] == "VALID"
    assert fit["kappa_sample_count"] == 30
    # MMRS owns an approximate logarithm; assert bps-to-relative scale,
    # not equality with an independently implemented regression.
    assert D("8000") < D(fit["kappa"]) < D("12000")
    assert D(fit["kappa_fit_r_squared"]) > D("0.98")
    assert fit["kappa_as_of_ms"] == fill_ms
    repeated = quote(model, now=fill_ms)
    assert repeated["kappa"] == fit["kappa"]  # no quote-time EWMA advancement
    stale = quote(model, now=fill_ms + 30001)
    assert stale["kappa_source"] == PRIOR
    assert stale["kappa_fit_gap"] == "STALE_MMRS_FIT"
    assert D(stale["kappa"]) == 10000


@pytest.mark.parametrize("mid,q", [("0", "0"), ("NaN", "0"), ("100", "Infinity")])
def test_rejects_invalid_decimal_strings(mid, q):
    with pytest.raises(ValueError):
        native.NettingModel("BTCUSDT").quote(mid, q, [("99", "1")], [("101", "1")], 1000)


def test_rejects_bad_fill_time_zero_distance_and_backward_market_time():
    model = native.NettingModel("BTCUSDT")
    with pytest.raises(ValueError):
        model.record_fill("100", "99", 1000, 1000)
    with pytest.raises(ValueError):
        model.record_fill("100", "100", 1000, 2000)
    quote(model, now=2000)
    with pytest.raises(ValueError):
        quote(model, now=1000)
    model.trade("100", "1", False, 1000)  # Earlier than quote is valid.
    with pytest.raises(ValueError, match='backward trade timestamp'):
        model.trade("100", "1", False, 999)


@pytest.mark.parametrize("times,step,gap", [
    ([3320, 2718, 2226, 1822, 1492, 1221], "0.2", "nonpositive raw decay"),
    # This exact decimal vector has tiny positive raw decay from native
    # finite-precision regression, below min_k; not nonpositive decay.
    ([2000] * 6, "0.2", "raw decay outside configured bounds"),
    # Flat rate exactly one has ln(rate)=0: preserve a true nonpositive
    # flat-regression case separately from the finite-precision vector above.
    ([1000] * 6, "0.2", "nonpositive raw decay"),
    ([1221, 1492, 1822, 2226, 2718, 3320], "0.001", "raw decay outside configured bounds"),
    ([1221, 1492, 1822, 2226, 2718, 3320], "4", "raw decay outside configured bounds"),
])
def test_native_rejects_nonphysical_and_out_of_bounds_raw_decay(times, step, gap):
    model = native.NettingModel("INVALID-FIT")
    for i in range(30):
        bps = D(i % 6 + 1) * D(step)
        fill = 100000 + i * 1000
        price = D(100) * (1 - bps / 10000)
        assert not model.record_fill("100", str(price), fill - times[i % 6], fill)
    result = quote(model, now=fill)
    assert result["kappa_source"] == PRIOR
    assert result["kappa_fit_gap"] == "invalid market state: " + gap
    assert result["kappa_as_of_ms"] is None


def test_vpin_policy_provenance_distinguishes_omitted_from_explicit_defaults():
    default = quote(native.NettingModel("DEFAULT"))
    assert default["vpin_policy_source"] == "DEFAULT_UNCALIBRATED_RUNTIME_POLICY"
    explicit = quote(native.NettingModel("EXPLICIT", "1", 50))
    assert explicit["vpin_policy_source"] == "EXPLICIT_RUNTIME_BASE_VOLUME_POLICY"
