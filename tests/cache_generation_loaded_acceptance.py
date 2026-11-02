"""Explicit loaded Cache-owner acceptance for the unified NT wheel."""
import json

def test_loaded_cache_snapshot_is_detached_and_generation_survives_reset():
    from nautilus_trader.common import Cache
    cache = Cache()
    assert callable(getattr(Cache, 'state_generation', None))
    assert callable(getattr(Cache, 'owned_state_snapshot_json', None))
    before = cache.state_generation()
    detached = json.loads(cache.owned_state_snapshot_json())
    assert detached['generation'] == before
    assert detached['orders_open'] == []
    assert detached['orders_inflight'] == []
    assert detached['positions_open'] == []
    cache.reset()
    reset = json.loads(cache.owned_state_snapshot_json())
    assert reset['owner_id'] == detached['owner_id']
    assert json.loads(Cache().owned_state_snapshot_json())['owner_id'] != detached['owner_id']
    assert cache.state_generation() > before
    assert detached['generation'] == before
