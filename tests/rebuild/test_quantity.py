"""Source integration gates only; native behavior lives in newnetting_quantity.rs.

Do not mistake these checks for execution of the rebuilt Rust artifact.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "crates/lattice-adapter/src"


def test_inventory_has_one_typed_nt_quantity_and_no_retired_owners():
    text = (SRC / "maker_inventory.rs").read_text()
    assert "pub struct NetPositionBase" in text
    assert "pub struct MidPrice" in text
    for retired in ("target_notional", "current_gross_notional", "decide_with_pending", "CloseLeg", "plan_passive_closes"):
        assert retired not in text


def test_ladder_only_consumes_supplied_prices_and_has_rich_floor_errors():
    text = (SRC / "maker_ladder.rs").read_text()
    assert "pub struct PricedLevel" in text
    assert "pub struct FloorViolation" in text
    for retired in ("extra_distance_bps", "base_bid", "base_ask", "floor_tick", "OmissionReason"):
        assert retired not in text


def test_native_behavior_suite_is_present():
    text = (ROOT / "crates/lattice-adapter/tests/newnetting_quantity.rs").read_text()
    assert "price_101_budget_5_is_a_rich_error" in text
    assert "floor_is_shared_and_does_not_clip_to_remaining_capital" in text
