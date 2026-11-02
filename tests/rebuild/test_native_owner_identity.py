"""Must execute against the final native wheel, not wrapper-identity fixtures."""
from nautilus_trader.common import Cache


def test_cache_shared_owner_is_native_rc_identity():
    cache = Cache()
    independent = Cache()
    assert cache.shares_owner(cache)
    assert not cache.shares_owner(independent)
