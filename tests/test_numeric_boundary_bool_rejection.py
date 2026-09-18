import pytest

from scripts.runtime_quote_state import RuntimeQuoteState
from scripts.signal_state_store import SignalStateStore


def test_numeric_signal_and_queue_fields_reject_boolean_values():
    store = SignalStateStore(("BTC",))
    with pytest.raises(ValueError, match="invalid signal state"):
        store.update("BTC", 1, ofi=True, queue_pressure=0.0, realized_volatility=0.1)

    state = RuntimeQuoteState("BTC")
    with pytest.raises(ValueError, match="invalid queue context"):
        state.record_queue_context({"own_ahead": False, "same_side_depth": 1.0, "opposite_depth": 1.0})
