import pytest

from scripts.subscription_control import PreloadedSubscriptionRegistry


def test_registry_isolates_preloaded_instruments_and_rejects_unknowns():
    registry = PreloadedSubscriptionRegistry(("BTCUSDT.BINANCE", "ETHUSDT.BINANCE"))
    assert registry.subscribe("BTCUSDT.BINANCE") == (True, "subscribed")
    assert registry.subscribe("ETHUSDT.BINANCE") == (True, "subscribed")
    assert registry.unsubscribe("BTCUSDT.BINANCE") == (True, "unsubscribed")
    assert registry.is_subscribed("ETHUSDT.BINANCE")
    assert not registry.is_subscribed("BTCUSDT.BINANCE")
    assert registry.subscribe("SOLUSDT.BINANCE") == (False, "unknown_instrument")


def test_registry_duplicate_and_failed_operations_do_not_mutate_state():
    registry = PreloadedSubscriptionRegistry(("BTCUSDT.BINANCE",))
    assert registry.subscribe("BTCUSDT.BINANCE") == (True, "subscribed")
    before = registry.snapshot()
    assert registry.subscribe("BTCUSDT.BINANCE") == (False, "already_subscribed")
    assert registry.snapshot() == before
    assert registry.unsubscribe("ETHUSDT.BINANCE") == (False, "unknown_instrument")
    assert registry.snapshot() == before


def test_registry_resubscribe_is_explicit_and_idempotency_is_fail_closed():
    registry = PreloadedSubscriptionRegistry(("BTCUSDT.BINANCE",))
    assert registry.subscribe("BTCUSDT.BINANCE") == (True, "subscribed")
    assert registry.unsubscribe("BTCUSDT.BINANCE") == (True, "unsubscribed")
    assert registry.subscribe("BTCUSDT.BINANCE") == (True, "subscribed")
    assert registry.unsubscribe("BTCUSDT.BINANCE") == (True, "unsubscribed")
    with pytest.raises(ValueError, match="preloaded"):
        PreloadedSubscriptionRegistry(("BTCUSDT.BINANCE", "BTCUSDT.BINANCE"))