from dataclasses import fields
from strategies.l2_inventory_mm import LimitIntent


def test_native_limit_intent_carries_explicit_reduce_only_purpose():
    assert 'reduce_only' in {field.name for field in fields(LimitIntent)}
