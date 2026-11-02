def test_static_subscription_batch_registers_native_actor_handlers():
    from types import SimpleNamespace as NS
    from nautilus_trader.model import InstrumentId
    from strategies.l2_inventory_mm import L2InventoryMM
    iid = InstrumentId.from_str('SPYUSDT-PERP.BINANCE')
    commands = []
    strategy = NS(_subscription_queue=[iid], _inflight_batch=(), batch_size=1, _subscribed=set(),
                  subscribe_instrument_status=lambda i: commands.append('status'),
                  subscribe_quotes=lambda i: commands.append('quotes'),
                  subscribe_trades=lambda i: commands.append('trades'),
                  subscribe_book_deltas=lambda *a, **kw: commands.append(('book', a, kw)),
                  subscribe_book_at_interval=lambda *a, **kw: commands.append(('snapshot', a, kw)))
    L2InventoryMM._start_next_subscription_batch(strategy)
    from nautilus_trader.model import BookType
    assert commands == ['status', 'quotes', 'trades',
                        ('book', (iid, BookType.L2_MBP), {'managed': True}),
                        ('snapshot', (iid, BookType.L2_MBP, 1000), {})]
    assert strategy._subscribed == {iid}
    L2InventoryMM._start_next_subscription_batch(strategy)
    assert len(commands) == 5
