"""Offline release-binding contracts for native inventory sizing and ladders."""
import importlib.util
from decimal import Decimal
from pathlib import Path
import unittest


def load_module():
    path = Path(__file__).resolve().parents[1] / "target/release/lattice_py.so"
    spec = importlib.util.spec_from_file_location("lattice_py", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inventory_config():
    return dict(target_notional="0", soft_band_notional="100",
                hard_min_notional="-500", hard_max_notional="500",
                buy_weight_at_target="0.5", sell_weight_at_target="0.5",
                max_gross_notional="1000")


def ladder_config():
    return dict(base_bid="99", base_ask="101", midpoint="100",
                tick_size="0.1", step_size="0.1", min_quantity="0.1",
                min_notional="1", bid_budget="100", ask_budget="100")
