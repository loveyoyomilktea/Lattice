from lattice_py import reconcile_remote_snapshot


def test_python_remote_reconciliation_keeps_foreign_orders_out():
    result = reconcile_remote_snapshot(
        "LATTICE-A",
        [("LATTICE-A-BID-1", "NEW"), ("OTHER-BID-1", "NEW")],
        [("BTCUSDT.BINANCE", 0.0)],
    )
    assert result == (1, 1, 0, False)


def test_python_remote_reconciliation_keeps_foreign_multisymbol_state_closed():
    result = reconcile_remote_snapshot(
        "LATTICE-A",
        [("LATTICE-A-BTC-BID-1", "NEW"), ("OTHER-ETH-BID-1", "NEW")],
        [("BTCUSDT-PERP.BINANCE", 0.0), ("ETHUSDT-PERP.BINANCE", 0.0)],
    )
    assert result == (1, 1, 0, False)


def test_python_remote_reconciliation_blocks_nonzero_position():
    result = reconcile_remote_snapshot(
        "LATTICE-A",
        [],
        [("BTCUSDT.BINANCE", 0.002)],
    )
    assert result == (0, 0, 1, False)
