import pytest

from scripts.runtime_universe import RuntimeUniverse


def test_direct_runtime_universe_rejects_duplicate_or_unknown_active_symbols():
    metadata = {"BTCUSDT": {"tick_size": 0.01}}
    with pytest.raises(ValueError, match="symbols"):
        RuntimeUniverse(metadata, ("BTCUSDT", "BTCUSDT"))
    with pytest.raises(ValueError, match="metadata"):
        RuntimeUniverse(metadata, ("ETHUSDT",))
