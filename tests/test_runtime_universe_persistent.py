import importlib.util
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


def native():
    spec = importlib.util.spec_from_file_location('lattice_py', ROOT / 'target/release/lattice_py.so')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_persistent_preload_is_isolated_between_livenode_owners():
    module = native()
    assert hasattr(module, 'RuntimeUniverse'), 'persistent Rust-owned universe missing'
    universe = module.RuntimeUniverse(['BTCUSDT', 'ETHUSDT', 'SOLUSDT'])
    second = module.RuntimeUniverse(['BTCUSDT'])
    universe.pause('BTCUSDT')
    assert universe.permit('BTCUSDT') == 'Paused'
    assert universe.active_symbols() == ['ETHUSDT', 'SOLUSDT']
    assert second.permit('BTCUSDT') == 'Active'
    assert not universe.admitted('BTCUSDT')
    with pytest.raises(ValueError):
        universe.resume('BTCUSDT', False, True)
    assert universe.permit('BTCUSDT') == 'Paused'
    universe.resume('BTCUSDT', True, True)
    assert universe.admitted('BTCUSDT')
    with pytest.raises(ValueError):
        universe.pause('FOREIGN')
    with pytest.raises(ValueError):
        module.RuntimeUniverse(['BTCUSDT', 'BTCUSDT'])
