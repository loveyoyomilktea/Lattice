"""Characterize canonical native SIM observations; NT owns accounting/admission."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest


@pytest.fixture
def bridge():
    path = Path(__file__).resolve().parents[1] / 'target/release/lattice_py.so'
    assert path.is_file(), 'Canonical release extension must be built before this test'
    spec = spec_from_file_location('lattice_py', path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert Path(module.__file__).resolve() == path.resolve()
    return module.NettingAttribution()


def native_fill():
    from nautilus_trader.core import UUID4
    from nautilus_trader.model import (
        AccountId, ClientOrderId, Currency, InstrumentId, LiquiditySide,
        Money, OrderFilled, OrderSide, OrderType, Price, Quantity, StrategyId,
        TradeId, TraderId, VenueOrderId,
    )
    return OrderFilled(
        trader_id=TraderId('TESTER-001'), strategy_id=StrategyId('SIM-001'),
        instrument_id=InstrumentId.from_str('BTCUSDT.BINANCE'),
        client_order_id=ClientOrderId('O-1'), venue_order_id=VenueOrderId('V-1'),
        account_id=AccountId('BINANCE-001'), trade_id=TradeId('T-1'),
        order_side=OrderSide.BUY, order_type=OrderType.LIMIT,
        last_qty=Quantity.from_str('2'), last_px=Price.from_str('99'),
        currency=Currency.from_str('USDT'), liquidity_side=LiquiditySide.MAKER,
        event_id=UUID4(), ts_event=1, ts_init=2, reconciliation=False,
        commission=Money.from_str('0.10 USDT'),
    )


def test_applied_nt_fill_directly_derives_sim_without_economics_ledger(bridge):
    event = native_fill()
    instrument = str(event.instrument_id)
    bridge.on_quote(instrument, 99.0, 101.0, 0)
    row = bridge.on_fill(
        instrument, str(event.trade_id), str(event.last_px), str(event.last_qty),
        str(event.order_side), str(event.commission.as_decimal()),
        str(event.currency), int(event.ts_event), 'MAKER_ENTRY',
        liquidity_side=str(event.liquidity_side),
    )
    assert dict(row) == {
        'source': 'NT', 'instrument_id': instrument, 'trade_id': str(event.trade_id),
        'last_px': str(event.last_px), 'last_qty': str(event.last_qty),
        'order_side': 'BUY', 'commission': str(event.commission.as_decimal()),
        'currency': 'USDT', 'ts_event': 1, 'role': 'MAKER_ENTRY',
        'liquidity_side': 'MAKER',
    }
    bridge.on_quote(instrument, 109.0, 111.0, 1_000_000_001)
    snapshot = bridge.snapshot()
    assert snapshot['fill_updates'] == 1
    assert snapshot['nt_raw'] == [row]
    sim = snapshot['native_sim']
    assert sim['source'] == 'SIM'
    assert sim['markout_values'] == [-20.0, None, None, None]
    assert sim['markout_sample_counts'] == [1, 0, 0, 0]
    assert sim['spread_capture'] == 2.0


def test_bridge_requires_own_prior_instrument_quote_before_fill(bridge):
    bridge.on_quote('ETHUSDT.BINANCE', 99.0, 101.0, 0)
    before = bridge.snapshot()
    with pytest.raises(ValueError, match='prior QuoteTick'):
        bridge.on_fill('BTCUSDT.BINANCE', 'T-1', '99', '2', 'BUY', None,
                       None, 1, 'MAKER_ENTRY')
    assert bridge.snapshot() == before


def test_missing_horizon_quote_stays_unavailable_without_old_mid_backfill(bridge):
    instrument = 'BTCUSDT.BINANCE'
    bridge.on_quote(instrument, 99.0, 101.0, 0)
    bridge.on_fill(instrument, 'T-1', '99', '2', 'BUY', None, None, 1, 'MAKER_ENTRY')
    assert callable(getattr(bridge, 'resolve_markouts', None)), (
        'NettingAttribution must expose the native horizon-resolution passthrough'
    )
    bridge.resolve_markouts(instrument, 2_000_000_000, None)
    snapshot = bridge.snapshot()['native_sim']
    assert snapshot['markout_values'] == [None, None, None, None]
    assert snapshot['markout_sample_counts'] == [0, 0, 0, 0]
    assert snapshot['markout_unavailable_counts'] == [1, 0, 0, 0]
    # A later quote must not retroactively populate an expired horizon.
    bridge.on_quote(instrument, 109.0, 111.0, 2_000_000_001)
    snapshot = bridge.snapshot()['native_sim']
    assert snapshot['markout_values'] == [None, None, None, None]
    assert snapshot['markout_sample_counts'] == [0, 0, 0, 0]
    assert snapshot['markout_unavailable_counts'] == [1, 0, 0, 0]


def test_raw_fill_history_retains_exact_nt_values_not_only_counts(bridge):
    # Position accounting is NT-owned and not exposed by this observer. Exercise
    # canonical raw observation history instead of retired bridge-only PnL fields.
    instrument = 'BTCUSDT.BINANCE'
    bridge.on_quote(instrument, 99.0, 101.0, 0)
    for trade_id, amount, role in [
        ('T-1', '0.100000000000000001', 'MAKER_ENTRY'),
        ('T-2', '-0.050000000000000001', 'MAKER_CLOSE'),
    ]:
        bridge.on_fill(instrument, trade_id, '99.000000000000000001', '2',
                       'BUY', amount, 'USDT', 1, role, liquidity_side='MAKER')
    snapshot = bridge.snapshot()
    assert snapshot['fill_updates'] == 2
    assert [row['commission'] for row in snapshot['nt_raw']] == [
        '0.100000000000000001', '-0.050000000000000001']
    assert [row['role'] for row in snapshot['nt_raw']] == ['MAKER_ENTRY', 'MAKER_CLOSE']
    assert all(row['last_px'] == '99.000000000000000001' for row in snapshot['nt_raw'])
    summary = bridge.snapshot(include_history=False)
    assert summary['nt_raw'] == []
    assert summary['native_sim'] == snapshot['native_sim']
    assert summary['fill_updates'] == 2
