"""Retained real native Cache checkpoint guards, not Redis durability proof.

Old app wire-parser tests are retired; these exercise the original native owner
and the new controller's no-backend boundary without any fake Cache.
"""
import pytest


def test_native_cache_without_database_rejects_checkpoint_and_restore():
    from nautilus_trader.common import Cache
    cache = Cache()
    with pytest.raises(ValueError, match='requires a cache database'):
        cache.request_protection_checkpoint_read('offline:checkpoint', 1)
    with pytest.raises(ValueError, match='requires a cache database'):
        cache.request_protection_checkpoint('offline:checkpoint', None, 1, b'{}', b'{}', 1)
    with pytest.raises(ValueError):
        cache.poll_protection_checkpoint_read(1)
    with pytest.raises(ValueError):
        cache.poll_protection_checkpoint(1)


def test_new_controller_retains_exact_original_native_cache_owner():
    from nautilus_trader.common import Cache
    from strategies.universe_controller import CacheProtectionCheckpoint
    cache = Cache()
    checkpoint = CacheProtectionCheckpoint(cache, 'RETAINED-001')
    assert checkpoint.cache is cache
    with pytest.raises(ValueError, match='requires a cache database'):
        checkpoint.request_write(1, runtime_payload=b'{}')
    assert checkpoint.confirmed_version is None
    assert checkpoint.pending is None
    with pytest.raises(TypeError, match='original native Cache'):
        CacheProtectionCheckpoint(object(), 'RETAINED-001')
