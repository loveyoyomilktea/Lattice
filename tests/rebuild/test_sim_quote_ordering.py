"""Loaded native regression: exchange millisecond timestamps are not sequences."""
from test_netting_sim import native


def test_same_timestamp_quotes_and_exact_repeat():
    owner = native().NettingAttribution()
    ts = 1_000_000_000
    owner.on_quote("BTC", 99.0, 101.0, ts)
    quote = owner.on_quote("BTC", 100.0, 102.0, ts)
    assert quote["midpoint"] == 101.0
    assert quote["ts_event"] == ts
    assert owner.snapshot()["quote_updates"] == 2
    owner.on_quote("BTC", 100.0, 102.0, ts)
    assert owner.snapshot()["quote_updates"] == 2
    stale = owner.on_quote("BTC", 98.0, 100.0, ts - 1)
    assert stale["status"] == "rejected_out_of_order"
    snapshot = owner.snapshot()
    assert snapshot["quote_updates"] == 2
    assert snapshot["quote_duplicate_noops"] == 1
    assert snapshot["quote_out_of_order_rejections"] == 1
    owner.on_quote("BTC", 101.0, 103.0, ts + 1)
    assert owner.snapshot()["quote_updates"] == 3


def test_quote_ordering_is_native_owned_source_contract():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    source = (root / "crates/lattice-adapter/src/sim_attribution.rs").read_text()
    binding = (root / "crates/lattice-py/src/netting_sim.rs").read_text()
    assert "ts_event <= quote.2" not in source
    assert "ts_event < quote.2" in source
    assert "bid_price == quote.3 && ask_price == quote.4" in source
    assert source.index('if status == "accepted"') < source.index('.resolve_markouts(ts_event, midpoint)')
    for status in ("accepted", "duplicate_noop", "rejected_out_of_order"):
        assert f'"{status}"' in source
    for counter in ("quote_duplicate_noops", "quote_out_of_order_rejections"):
        assert counter in source
        assert counter in binding
