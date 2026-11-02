"""Offline real-NT constructor checks; never connect clients or run the node."""
import json
import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def native():
    spec = importlib.util.spec_from_file_location('lattice_py', ROOT / 'target/release/lattice_py.so')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_native_strategy_requires_injected_quote_service_and_preserves_universe():
    from strategies.l2_inventory_mm import L2InventoryMM
    from nautilus_trader.trading import Strategy
    owner = native().RuntimeUniverse(['BTCUSDT'])
    owner.pause('BTCUSDT')
    # An account-bearing object without the quote protocol is never a service.
    from types import SimpleNamespace
    from nautilus_trader.model import AccountId
    with pytest.raises(TypeError, match='quote'):
        L2InventoryMM(('BTCUSDT-PERP.BINANCE',), owner,
                      SimpleNamespace(account_id=AccountId.from_str('BINANCE-001')))
    strategy = L2InventoryMM(('BTCUSDT-PERP.BINANCE',), owner, None)
    assert isinstance(strategy, Strategy)
    assert strategy.runtime_universe is owner
    assert strategy.native_quote_owner is None
    assert str(strategy.config.oms_type) == 'NETTING'
    assert strategy.config.manage_stop is False  # True invokes NT market exit/flatten.
    assert not owner.admitted('BTCUSDT')
    with pytest.raises(RuntimeError, match='quote service'):
        strategy.require_quote_service()


def test_cli_help_is_offline_and_default_universe_is_complete():
    import run
    args = run.parser().parse_args([])
    config = run.load_config(args.config)
    assert args.backend == 'sandbox'
    parts = run.sandbox_components(config)
    assert len(parts['instrument_ids']) == 20
    assert parts['execution_engine'].load_cache is True
    assert parts['execution_engine'].reconciliation is True
    assert parts['cache'].flush_on_start is False
    assert parts['sandbox'].default_leverage == 10
    assert str(parts['sandbox'].oms_type) == 'NETTING'
    assert len(config['symbols']) == 20
    assert len(set(config['symbols'])) == 20
    result = subprocess.run([sys.executable, str(ROOT / 'run.py'), '--help'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'sandbox' in result.stdout
    with pytest.raises(SystemExit):
        run.parser().parse_args(['--backend', 'live'])


def test_real_native_order_factory_and_cache_typed_plan_validation():
    from decimal import Decimal
    from types import SimpleNamespace
    from nautilus_trader.common import Cache, Clock, OrderFactory
    from nautilus_trader.model import (
        BookType, InstrumentId, OrderBook, OrderSide, Price, Quantity,
        StrategyId, TraderId,
    )
    from strategies.l2_inventory_mm import (
        L2InventoryMM, QuoteRequest, QuotePlan, LimitIntent, CancelIntent,
    )
    iid = InstrumentId.from_str('BTCUSDT-PERP.BINANCE')
    cache = Cache()
    factory = OrderFactory(TraderId.from_str('TEST-001'), StrategyId.from_str('MM-001'), Clock.new_test())
    price, quantity = Price.from_str('100.00'), Quantity.from_str('0.001')
    order = factory.limit(iid, OrderSide.BUY, quantity, price, post_only=True, reduce_only=False)
    assert order.is_post_only
    assert not order.is_reduce_only
    assert cache.orders_open(instrument_id=iid) == []
    assert cache.positions_open(instrument_id=iid) == []
    request = QuoteRequest(None, OrderBook(iid, BookType.L2_MBP), Decimal('-0.001'), (), (), 1, native().RuntimeUniverse(['BTCUSDT']))
    L2InventoryMM.validate_plan(QuotePlan((LimitIntent(OrderSide.BUY, price, quantity),)), request)
    with pytest.raises(TypeError, match='typed QuotePlan'):
        L2InventoryMM.validate_plan(None, request)
    with pytest.raises(ValueError, match='not owned'):
        L2InventoryMM.validate_plan(QuotePlan((CancelIntent(order.client_order_id),)), request)


def test_missing_service_and_controller_are_fail_closed_without_node_build():
    import run
    from strategies.l2_inventory_mm import L2InventoryMM
    owner = native().RuntimeUniverse(['BTCUSDT'])
    owner.pause('BTCUSDT')
    strategy = L2InventoryMM(('BTCUSDT-PERP.BINANCE',), owner, None)
    with pytest.raises(RuntimeError, match='quote service'):
        strategy.on_start()
    with pytest.raises(RuntimeError, match='controller'):
        strategy.runtime_universe_command({'action': 'resume', 'symbol': 'BTCUSDT'})
    missing = run.missing_native_exports(native())
    if missing:
        with pytest.raises(RuntimeError, match='native exports unavailable.*step 8'):
            run.run([])
    assert not owner.admitted('BTCUSDT')
    # NT cache access must not be silently replaced by a fabricated snapshot.
    with pytest.raises(RuntimeError, match='registered'):
        strategy.observed_status()


def test_check_startup_constructs_real_nt_and_reports_loaded_gap():
    result = subprocess.run([sys.executable, str(ROOT / 'run.py'), '--check-startup'],
                            capture_output=True, text=True)
    assert result.returncode in (0, 2), result.stderr
    assert result.stdout.splitlines(), result.stderr
    # NT disposal logging may flush after the machine-readable startup report.
    reports = []
    for line in result.stdout.splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and 'nt_node_constructed' in value:
            reports.append(value)
    assert len(reports) == 1, result.stdout
    report = reports[0]
    assert report['nt_node_constructed'] is True
    assert report['controller_bound'] is True
    assert report['admission'] == 'CLOSED'
    assert report['orders_submitted'] == 0
    assert report['execution_client'] is False
    assert report['redis_connected'] is False
    assert report['node_run'] is False
    assert report['instrument_count'] == 20
    assert len(report['paused_symbols']) == 20
    if report['missing_native_exports']:
        assert result.returncode == 2
        assert report['status'] == 'BLOCKED'
        assert 'step 8' in report['reason']
    else:
        assert result.returncode in (0, 2)


def test_default_composition_has_typed_ids_and_single_controller_registration():
    import run
    from nautilus_trader.common import Environment
    from nautilus_trader.live import LiveNode
    from nautilus_trader.model import AccountId, InstrumentId, TraderId
    config = run.load_config(run.parser().parse_args([]).config)
    strategy, controller = run.compose(config, native())
    service = strategy.native_quote_owner
    assert all(isinstance(iid, InstrumentId) for iid in service.instrument_ids)
    assert service.account_id == AccountId.from_str('BINANCE-001')
    assert service.runtime_universe is controller.runtime_universe is strategy.runtime_universe
    assert not any(strategy.runtime_universe.admitted(s) for s in config['symbols'])
    node = LiveNode.builder('STARTUP-TEST', TraderId.from_str('CHECK-001'), Environment.SANDBOX).build()
    try:
        controller.bind(strategy, node)
        assert controller.node is node
        assert controller.strategy is strategy
        with pytest.raises(RuntimeError, match='already bound'):
            controller.bind(strategy, node)
    finally:
        node.dispose()
