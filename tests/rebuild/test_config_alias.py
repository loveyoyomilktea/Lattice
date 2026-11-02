def test_binance_python_config_alias_is_one_native_type():
    from nautilus_trader.adapters.binance import BinanceExecClientConfig, BinanceExecutionClientConfig
    assert BinanceExecClientConfig is BinanceExecutionClientConfig
    from nautilus_trader.model import AccountId
    account_id = AccountId("BINANCE-001")
    value = BinanceExecClientConfig(account_id=account_id, futures_leverages={'SPYUSDT': 10})
    assert value.futures_leverages == {'SPYUSDT': 10}
    assert value.account_id == account_id
    assert type(value) is BinanceExecutionClientConfig
