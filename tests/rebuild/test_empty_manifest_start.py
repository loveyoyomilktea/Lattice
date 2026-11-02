def test_service_constructs_before_native_manifest_restore():
    import lattice_py
    from nautilus_trader.model import AccountId, InstrumentId
    from strategies.netting_service import NettingService
    owner = lattice_py.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    service = NettingService(lattice_py, account_id=AccountId.from_str('BINANCE-001'),
        instrument_ids=[InstrumentId.from_str('XAUUSDT-PERP.BINANCE')], runtime_universe=owner)
    assert service._membership_key is None
    assert service._allocation_ids() == ()
