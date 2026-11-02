"""Native Strategy registration preserves all market streams without claiming readiness."""
from types import SimpleNamespace


def test_target_native_registration_requests_authoritative_mark_index_funding():
    from test_universe_controller import native, controller_module
    from nautilus_trader.common import Environment
    from nautilus_trader.live import LiveNode
    from nautilus_trader.model import BookType, InstrumentId, TraderId
    from strategies.l2_inventory_mm import L2InventoryMM

    owner = native.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=1,
        members=[('SPYUSDT', 'Paused', 1, 1)]))
    c = controller_module.UniverseController(owner)
    iid = InstrumentId.from_str('SPYUSDT-PERP.BINANCE')
    strategy = L2InventoryMM([iid], owner, None, controller=c)
    node = LiveNode.builder('LOCAL-STREAMS', TraderId.from_str('STREAMS-001'), Environment.SANDBOX).build()
    try:
        c.bind(strategy, node)
        c._restore_status = 'PRESENT'
        # Test the real registered Strategy methods, not a generated business wire.
        c._subscription_ids.clear()
        calls = []
        for stream in ('quotes', 'trades', 'book_deltas', 'mark_prices', 'index_prices', 'funding_rates'):
            original = getattr(strategy, 'subscribe_' + stream)
            def subscribe(instrument_id, *args, _stream=stream, _original=original, **kwargs):
                calls.append((_stream, instrument_id, args, kwargs))
                return _original(instrument_id, *args, **kwargs)
            setattr(strategy, 'subscribe_' + stream, subscribe)
        # Explicit local scope boundary; no venue clients or invented remote evidence.
        c.native_handle = SimpleNamespace(reconciliation_scope_snapshot=lambda: dict(
            scope_mode='Explicit', ids=[str(iid)], version=1, session='local-stream-session'))
        op = dict(command=dict(action='resume', symbol='SPYUSDT', operation_id='resume-spy'),
                  receipt=dict(status='ACCEPTED'))
        c._prepare(op)
        assert {row[0] for row in calls} == {'mark_prices', 'index_prices', 'funding_rates'}
        assert len(calls) == 3
        assert all(row[1] == iid for row in calls)
        strategy._subscription_queue = [iid]
        strategy._start_next_subscription_batch()
        assert {row[0] for row in calls} == {
            'quotes', 'trades', 'book_deltas', 'mark_prices', 'index_prices', 'funding_rates'}
        assert len(calls) == 6
        book = next(row for row in calls if row[0] == 'book_deltas')
        assert book[2] == (BookType.L2_MBP,)
        assert book[3] == {'managed': True}
        from nautilus_trader.common import Cache
        assert type(c.cache) is Cache
        assert type(strategy.cache) is Cache
        assert strategy.cache.order_book_snapshot(iid) is None
        assert c.cache.instrument(iid) is None
        assert c.cache.order_book_snapshot(iid) is None
        assert op['receipt']['status'] == 'BLOCKED'
        assert op['receipt']['blocked_reason'] == 'NATIVE_INSTRUMENT_METADATA_UNAVAILABLE'
        assert owner.member_state('SPYUSDT') == 'Paused'
        assert not owner.admitted('SPYUSDT')
        assert not c.ready('SPYUSDT')
        assert c.checkpoint.pending is None
    finally:
        node.dispose()
