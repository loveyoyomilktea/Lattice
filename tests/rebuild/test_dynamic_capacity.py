import lattice_py
from nautilus_trader.model import AccountId, InstrumentId
from strategies.netting_service import NettingService


def test_membership_wire_has_no_fixed_twenty_symbol_limit():
    ids = tuple(InstrumentId.from_str(f"T{i}USDT-PERP.BINANCE") for i in range(21))
    owner = lattice_py.RuntimeUniverse.from_snapshot(dict(schema_version=1, universe_version=0, members=[]))
    service = NettingService(lattice_py, account_id=AccountId.from_str("BINANCE-001"),
                            instrument_ids=ids, runtime_universe=owner)
    assert service.instrument_ids == ids
