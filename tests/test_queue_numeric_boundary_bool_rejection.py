import pytest

from scripts.queue_context import build_queue_context
from scripts.queue_proxy_stats import summarize_queue_proxy


def test_queue_numeric_boundaries_reject_boolean_values():
    with pytest.raises(ValueError):
        build_queue_context("BUY", own_ahead=False, bid_size=1.0, ask_size=1.0, trade_qty=0.0, aggressor_side="SELL")
    with pytest.raises(ValueError):
        summarize_queue_proxy([True])
