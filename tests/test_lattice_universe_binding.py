from lattice_py import apply_universe_transaction


def test_python_universe_transaction_is_atomic():
    assert apply_universe_transaction(["BTCUSDT.BINANCE"], [("ETHUSDT.BINANCE", True)]) == (2, True)
    assert apply_universe_transaction(["BTCUSDT.BINANCE"], [("ETHUSDT.BINANCE", True), ("BTCUSDT.BINANCE", True)]) == (1, False)
