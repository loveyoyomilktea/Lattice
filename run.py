#!/usr/bin/env python3
"""Canonical Sandbox-only NT runner. --help never imports clients or starts IO.

CLI composition owns the paused RuntimeUniverse, controller and NettingService.
--check-startup constructs an in-memory NT node without clients, Redis or run().
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Load only this project's environment before any client/config composition.
from dotenv import load_dotenv
load_dotenv(ROOT / '.env', override=False)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--config', type=Path, default=ROOT / 'config/sandbox.json')
    result.add_argument('--backend', choices=('sandbox',), default='sandbox')
    result.add_argument('--redis-host', default=None)
    result.add_argument('--redis-port', type=int, default=None)
    result.add_argument('--check-startup', action='store_true',
                        help='offline NT/controller constructor check; never connects or runs')
    result.add_argument('--starting-balance', default='10000 USDT')
    return result


def load_config(path):
    config = json.loads(Path(path).read_text())
    if config.get('environment') != 'SANDBOX':
        raise ValueError('canonical runner supports SANDBOX config only')
    symbols = config['symbols']
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError('configured symbols must be nonempty and unique')
    for symbol in symbols:
        if not isinstance(symbol, str) or not symbol.isalnum() or not symbol.endswith('USDT'):
            raise ValueError(f'invalid USD-M symbol {symbol!r}')
    return config


def redis_parameters(config, *, env_path=None, redis_host=None, redis_port=None):
    """Read project-local secrets without mutating process/global environment."""
    from dotenv import dotenv_values
    fields = dict(config['persistence']['redis'])
    allowed = {'host', 'port', 'username', 'ssl', 'connection_timeout', 'response_timeout', 'password_env'}
    if set(fields) - allowed or not {'host', 'port', 'ssl', 'connection_timeout', 'response_timeout', 'password_env'} <= fields.keys():
        raise ValueError('explicit persistence.redis connection fields required')
    name = fields.pop('password_env')
    if name != 'LATTICE_REDIS_PASSWORD':
        raise ValueError('unsupported Redis credential environment name')
    values = dotenv_values(env_path or ROOT / '.env', interpolate=False)
    password = values.get(name)
    if not isinstance(password, str) or not password:
        raise ValueError('project.env requires LATTICE_REDIS_PASSWORD')
    if redis_host is not None:
        fields['host'] = redis_host
    if redis_port is not None:
        fields['port'] = redis_port
    if not isinstance(fields['host'], str) or not fields['host'] or type(fields['ssl']) is not bool:
        raise ValueError('invalid Redis connection fields')
    for key in ('port', 'connection_timeout', 'response_timeout'):
        if type(fields[key]) is not int or not 1 <= fields[key] <= 65535:
            raise ValueError('invalid Redis connection fields')
    return dict(fields, password=password, number_of_retries=0)


def sandbox_components(config, *, starting_balance='10000 USDT', redis_host=None, redis_port=None):
    """Construct configuration objects only; no node, Redis or network access."""
    from nautilus_trader.adapters.binance import (
        BinanceDataClientConfig, BinanceEnvironment, BinanceInstrumentProviderConfig,
        BinanceProductType,
    )
    from nautilus_trader.adapters.sandbox import SandboxExecutionClientConfig
    from nautilus_trader.common import CacheConfig
    from nautilus_trader.infrastructure import RedisCacheConfig
    from nautilus_trader.live import LiveExecutionEngineConfig
    from nautilus_trader.model import AccountId, AccountType, BookType, Money, OmsType, Venue

    ids = tuple(f'{symbol}-PERP.BINANCE' for symbol in config['symbols'])
    balance = Money.from_str(starting_balance)
    if str(balance.currency) != 'USDT' or balance.as_decimal() <= 0:
        raise ValueError('Sandbox requires one positive USDT starting balance')
    return {
        'instrument_ids': ids,
        'cache': CacheConfig(use_trader_prefix=True, use_instance_id=False,
                             flush_on_start=False, persist_account_events=True, save_market_data=False),
        'redis': RedisCacheConfig(**redis_parameters(config, redis_host=redis_host, redis_port=redis_port)),
        'execution_engine': LiveExecutionEngineConfig(
            load_cache=True, reconciliation=True, snapshot_orders=True,
            snapshot_positions=True, reconciliation_instrument_ids=list(ids),
            **{name: config['persistence'][name] for name in (
                'purge_closed_orders_interval_mins', 'purge_closed_orders_buffer_mins',
                'purge_closed_positions_interval_mins', 'purge_closed_positions_buffer_mins')}),
        'data': BinanceDataClientConfig(
            product_type=BinanceProductType.USD_M, environment=BinanceEnvironment.LIVE,
            base_url_http=config['api_endpoint'],
            instrument_provider=BinanceInstrumentProviderConfig(load_all=False, load_ids=list(ids))),
        'sandbox': SandboxExecutionClientConfig(
            venue=Venue('BINANCE'), account_id=AccountId.from_str('BINANCE-001'),
            starting_balances=[balance], oms_type=OmsType.NETTING,
            account_type=AccountType.MARGIN, default_leverage=10,
            book_type=BookType.L2_MBP, frozen_account=False, use_reduce_only=True),
    }


NATIVE_EXPORTS = ('RuntimeUniverse', 'NettingModel', 'NettingCorrelations',
                  'NettingAttribution', 'netting_allocations', 'netting_quantity',
                  'netting_portfolio_risk', 'netting_check_order')


def missing_native_exports(native):
    return [name for name in NATIVE_EXPORTS if not callable(getattr(native, name, None))]


def compose(config, native, *, runtime_universe=None, native_quote_owner=None,
            controller=None, execution_enabled=False):
    """Construct real owners; bootstrap permits remain closed before NT attachment."""
    from nautilus_trader.model import AccountId, InstrumentId
    from strategies.l2_inventory_mm import L2InventoryMM
    from strategies.netting_service import NettingService
    from strategies.universe_controller import UniverseController, initialize_runtime_universe

    if runtime_universe is None:
        if controller is not None:
            raise RuntimeError('controller requires its exact RuntimeUniverse')
        runtime_universe = initialize_runtime_universe(native, config['symbols'])
    if controller is None:
        controller = UniverseController(runtime_universe)
    if controller.runtime_universe is not runtime_universe:
        raise RuntimeError('canonical controller must share exact RuntimeUniverse')
    if any(runtime_universe.admitted(symbol) for symbol in config['symbols']):
        raise RuntimeError('startup RuntimeUniverse must be paused/recovery until canonical activation')
    ids = tuple(InstrumentId.from_str(f'{symbol}-PERP.BINANCE') for symbol in config['symbols'])
    if native_quote_owner is None:
        native_quote_owner = NettingService(
            native, account_id=AccountId.from_str('BINANCE-001'), instrument_ids=ids,
            runtime_universe=runtime_universe,
            num_levels=config['execution']['num_levels'],
            baseline_multiplier=config['execution']['baseline_multiplier'],
            risk_limits=config['risk'], allocation_policy='equal')
    strategy = L2InventoryMM(ids, runtime_universe, native_quote_owner,
                            execution_enabled=execution_enabled, controller=controller)
    strategy.require_quote_service()
    return strategy, controller


def check_startup(config, native, parts):
    """Exercise NT node registration in memory, without clients, run or Redis."""
    from nautilus_trader.common import Environment
    from nautilus_trader.live import LiveNode
    from nautilus_trader.model import TraderId

    missing = missing_native_exports(native)
    report = dict(status='BLOCKED', admission='CLOSED', orders_submitted=0,
                  execution_client=False, redis_connected=False, node_run=False,
                  native_module=str(native.__file__), missing_native_exports=missing,
                  nt_node_constructed=False, controller_bound=False, service_bound=False,
                  native_model_constructed=False)
    node = None
    try:
        strategy, controller = compose(config, native, execution_enabled=False)
        node = LiveNode.builder('LATTICE-STARTUP-CHECK', TraderId.from_str('LATTICE-SANDBOX-001'),
                                Environment.SANDBOX).build()
        report['nt_node_constructed'] = True
        controller.bind(strategy, node)  # This is the sole strategy registration.
        report['controller_bound'] = True
        report['instrument_count'] = len(parts['instrument_ids'])
        report['paused_symbols'] = list(config['symbols'])
        if missing:
            report['reason'] = ('native exports unavailable; loaded artifact requires step 8 rebuild: '
                                + ', '.join(missing))
        else:
            strategy.native_quote_owner.bind(strategy)
            report['service_bound'] = True
            native.NettingModel(str(strategy.instrument_ids[0]))
            report['native_model_constructed'] = True
            report['status'] = 'PASS_OFFLINE_CONSTRUCTION_ONLY'
            report['reason'] = 'constructors only; activation, market readiness and Redis recovery unproven'
    except (RuntimeError, ValueError, TypeError, AttributeError, ImportError) as exc:
        report['reason'] = str(exc)
    finally:
        if node is not None:
            node.dispose()
    print(json.dumps(report, sort_keys=True))
    return 2 if report['status'] == 'BLOCKED' else 0


def install_control(strategy, controller, config, *, runtime_dir=None):
    """Install after bind; strategy.on_start must call runtime_io.start_timer()."""
    import os
    from uuid import uuid4
    from strategies.control_socket import RuntimeIO
    from strategies.observability import create_event_sink
    directory = Path(runtime_dir or ROOT / 'runtime')
    session_id = uuid4().hex
    settings = config['sink']
    sink = create_event_sink(directory / f'observations-{session_id}.jsonl',
        max_file_bytes=settings['max_file_bytes'], max_files=settings['max_files'])
    runtime_io = RuntimeIO(strategy, controller, sink, directory / f'universe-{os.getpid()}.sock')
    strategy.runtime_io = runtime_io
    runtime_io.start()
    print(json.dumps({'control_socket': str(runtime_io.control.path), 'session_id': session_id}))
    return runtime_io


def run(argv=None, *, runtime_universe=None, native_quote_owner=None, controller=None):
    args = parser().parse_args(argv)
    config = load_config(args.config)
    import lattice_py as native
    parts = sandbox_components(config, starting_balance=args.starting_balance,
                               redis_host=args.redis_host, redis_port=args.redis_port)
    if args.check_startup:
        return check_startup(config, native, parts)
    missing = missing_native_exports(native)
    if missing:
        raise RuntimeError('native exports unavailable; loaded artifact requires step 8 rebuild: '
                           + ', '.join(missing))
    strategy, controller = compose(
        config, native, runtime_universe=runtime_universe,
        native_quote_owner=native_quote_owner, controller=controller,
        execution_enabled=config.get('trading_enabled') is True)
    from nautilus_trader.adapters.binance import BinanceDataClientFactory
    from nautilus_trader.adapters.sandbox import SandboxExecutionClientFactory
    from nautilus_trader.common import Environment
    from nautilus_trader.live import LiveNode
    from nautilus_trader.model import TraderId

    builder = (LiveNode.builder('LATTICE-NETTING-001', TraderId.from_str('LATTICE-SANDBOX-001'), Environment.SANDBOX)
               .with_cache_config(parts['cache'])
               .with_cache_database_factory(parts['redis'])
               .with_exec_engine_config(parts['execution_engine'])
               .with_reconciliation(True).with_load_state(True).with_save_state(True))
    node = (builder.add_data_client(None, BinanceDataClientFactory(), parts['data'])
            .add_simulated_exec_client(None, SandboxExecutionClientFactory(), parts['sandbox'])
            .build())
    runtime_io = None
    try:
        controller.bind(strategy, node)
        strategy.native_quote_owner.bind(strategy)
        runtime_io = install_control(strategy, controller, config)
        node.run()  # Installed NT native runner is synchronous.
    finally:
        try:
            if runtime_io is not None:
                runtime_io.close()
        finally:
            node.dispose()
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(run())
    except (RuntimeError, ValueError, TypeError) as exc:
        raise SystemExit(str(exc)) from exc
