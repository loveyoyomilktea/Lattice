from lattice_py import remove_reconciled_instrument


def test_python_removal_requires_terminal_reconciliation():
    assert remove_reconciled_instrument("BTCUSDT.BINANCE", "draining", 1, 0) == "owned_orders_remain"
    assert remove_reconciled_instrument("BTCUSDT.BINANCE", "draining", 0, 1) == "nonzero_position_remains"
    assert remove_reconciled_instrument("BTCUSDT.BINANCE", "draining", 0, 0) == "removed"
    assert remove_reconciled_instrument("BTCUSDT.BINANCE", "active", 0, 0) == "must_drain_before_removal"
