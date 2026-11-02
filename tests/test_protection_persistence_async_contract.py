import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_protection_persistence_uses_nonblocking_native_api_not_sync_snapshot():
    # Native Redis CAS persistence may block. A live protection caller must have
    # an actual nonblocking owner API; a Python thread cannot borrow NT Cache.
    from nautilus_trader.common import Cache
    assert callable(getattr(Cache, 'request_protection_checkpoint', None)), (
        'NOT_READY_NATIVE_PROTECTION_PERSISTENCE_ASYNC_API_MISSING')
