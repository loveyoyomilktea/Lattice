use lattice_adapter::compute_upstream_as_quotes as compute_adapter_quotes;
use lattice_core::admission::{admit_quote as rust_admit_quote, AdmissionError};
use lattice_core::economics::EconomicsInput;
use lattice_core::glft::{apply_glft_terminal_adjustment, GlftEnhancementConfig, PenaltyFunction};
use lattice_core::microstructure::microprice as core_microprice;
use lattice_core::quote_signals::{apply_signal_adjustments, QuoteSignalConfig};
use lattice_core::risk::{
    check_projected_portfolio_exposure, ExposureInput, PortfolioExposureInput,
};
use lattice_core::signals::{
    build_signal_snapshot as build_core_signal_snapshot, BookLevel, BookSnapshot, QueueState,
    SignalInput, SignalSnapshot, TradeSide,
};
use lattice_core::testnet::{evaluate_preflight, PositionMode as CorePositionMode, PreflightInput};
use lattice_core::universe::{InstrumentState, Universe, UniverseError};
use lattice_core::{
    compute_quote_plan, InventorySnapshot, MarketSnapshot, OrderPlan, OrderSide, QuoteConfig,
};
use lattice_lifecycle::flatten::FlattenTracker;
use lattice_lifecycle::remote::{reconcile, RemoteOrder, RemotePosition};
use lattice_lifecycle::{LifecycleEvent, ManagedOrder};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[pyclass]
struct PyFlattenTracker {
    inner: FlattenTracker,
}

#[pymethods]
impl PyFlattenTracker {
    #[new]
    fn new(target_quantity: f64) -> PyResult<Self> {
        Ok(Self {
            inner: FlattenTracker::new(target_quantity)
                .map_err(|error| PyValueError::new_err(format!("{error:?}")))?,
        })
    }

    fn record_entry_fill(&mut self, quantity: f64) -> PyResult<Option<f64>> {
        self.inner
            .record_entry_fill(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))
    }

    fn finalize_entry(&mut self) -> PyResult<()> {
        self.inner
            .finalize_entry()
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))
    }

    fn submit_flatten(&mut self, quantity: f64) -> PyResult<()> {
        self.inner
            .record_flatten_submit(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))
    }

    fn record_flatten_fill(&mut self, quantity: f64) -> PyResult<()> {
        self.inner
            .record_flatten_fill(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))
    }

    fn is_flat(&self) -> bool {
        self.inner.is_flat()
    }
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn build_signal_snapshot(
    levels: Vec<(f64, f64, f64, f64)>,
    sequence: u64,
    ts_event_ns: u64,
    prices: Vec<f64>,
    now_ns: u64,
    max_age_ns: u64,
    previous_levels: Option<Vec<(f64, f64, f64, f64)>>,
    own_ahead: Option<f64>,
    same_side_depth: Option<f64>,
    opposite_depth: Option<f64>,
    recent_trade_qty: Option<f64>,
    same_side_trade: Option<bool>,
) -> PyResult<std::collections::HashMap<String, f64>> {
    let levels = levels
        .into_iter()
        .map(|(bid, bid_size, ask, ask_size)| BookLevel {
            bid,
            bid_size,
            ask,
            ask_size,
        })
        .collect();
    let input = SignalInput {
        book: BookSnapshot {
            levels,
            sequence,
            ts_event_ns,
        },
        previous_book: previous_levels.map(|previous_levels| BookSnapshot {
            levels: previous_levels
                .into_iter()
                .map(|(bid, bid_size, ask, ask_size)| BookLevel {
                    bid,
                    bid_size,
                    ask,
                    ask_size,
                })
                .collect(),
            sequence: sequence.saturating_sub(1),
            ts_event_ns: ts_event_ns.saturating_sub(1),
        }),
        prices,
        queue: match (
            own_ahead,
            same_side_depth,
            opposite_depth,
            recent_trade_qty,
            same_side_trade,
        ) {
            (
                Some(own_ahead),
                Some(same_side_depth),
                Some(opposite_depth),
                Some(recent_trade_qty),
                Some(same_side_trade),
            ) => Some(QueueState {
                own_ahead,
                same_side_depth,
                opposite_depth,
                recent_trade_qty,
                recent_trade_side: if same_side_trade {
                    TradeSide::SameSide
                } else {
                    TradeSide::OppositeSide
                },
            }),
            (None, None, None, None, None) => None,
            _ => {
                return Err(PyValueError::new_err(
                    "queue fields must be all provided or all omitted",
                ))
            }
        },
    };
    let snapshot = build_core_signal_snapshot(&input, now_ns, max_age_ns)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let mut result = std::collections::HashMap::new();
    result.insert("sequence".to_owned(), snapshot.sequence as f64);
    result.insert("obi".to_owned(), snapshot.obi);
    result.insert(
        "realized_volatility".to_owned(),
        snapshot.realized_volatility,
    );
    result.insert("ofi".to_owned(), snapshot.ofi.unwrap_or(0.0));
    result.insert(
        "queue_pressure".to_owned(),
        snapshot.queue_pressure.unwrap_or(0.0),
    );
    Ok(result)
}
#[pyfunction]
fn compute_upstream_as_quotes(
    mid_price: f64,
    inventory: f64,
    risk_aversion: f64,
    volatility: f64,
    time_to_terminal_ms: u64,
    order_intensity: f64,
) -> PyResult<(f64, f64, bool, bool)> {
    let quote = compute_adapter_quotes(
        mid_price,
        inventory,
        risk_aversion,
        volatility,
        time_to_terminal_ms,
        order_intensity,
    )
    .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;

    Ok((quote.bid, quote.ask, quote.post_only, quote.reduce_only))
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn compute_signal_quote_plan(
    instrument: &str,
    levels: Vec<(f64, f64, f64, f64)>,
    sequence: u64,
    ts_event_ns: u64,
    prices: Vec<f64>,
    now_ns: u64,
    max_age_ns: u64,
    previous_levels: Option<Vec<(f64, f64, f64, f64)>>,
    own_ahead: Option<f64>,
    same_side_depth: Option<f64>,
    opposite_depth: Option<f64>,
    recent_trade_qty: Option<f64>,
    same_side_trade: Option<bool>,
    net_position: f64,
    mark_price: f64,
    max_abs_position: f64,
    gamma: f64,
    kappa: f64,
    volatility: f64,
    horizon_secs: f64,
    maker_fee_rate: f64,
    tick_size: f64,
    min_edge: f64,
    obi_weight: f64,
    ofi_weight: f64,
    queue_weight: f64,
    volatility_spread_weight: f64,
) -> PyResult<std::collections::HashMap<String, f64>> {
    let first = levels
        .first()
        .copied()
        .ok_or_else(|| PyValueError::new_err("levels must not be empty"))?;
    let signal = build_signal_snapshot(
        levels,
        sequence,
        ts_event_ns,
        prices,
        now_ns,
        max_age_ns,
        previous_levels,
        own_ahead,
        same_side_depth,
        opposite_depth,
        recent_trade_qty,
        same_side_trade,
    )?;
    let obi = *signal
        .get("obi")
        .ok_or_else(|| PyValueError::new_err("signal snapshot omitted obi"))?;
    let ofi = *signal
        .get("ofi")
        .ok_or_else(|| PyValueError::new_err("signal snapshot omitted ofi"))?;
    let queue_pressure = *signal
        .get("queue_pressure")
        .ok_or_else(|| PyValueError::new_err("signal snapshot omitted queue_pressure"))?;
    let realized_volatility = *signal
        .get("realized_volatility")
        .ok_or_else(|| PyValueError::new_err("signal snapshot omitted realized_volatility"))?;
    let microprice = core_microprice(first.0, first.1, first.2, first.3)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let market = MarketSnapshot {
        instrument: instrument.to_owned(),
        bid_price: first.0,
        ask_price: first.2,
        bid_size: first.1,
        ask_size: first.3,
        microprice,
        imbalance: obi,
        sequence,
        ts_event_ns,
    };
    let inventory = InventorySnapshot {
        net_position,
        mark_price,
        max_abs_position,
    };
    let baseline = compute_quote_plan(
        &market,
        &inventory,
        &QuoteConfig {
            gamma,
            kappa,
            volatility,
            horizon_secs,
            maker_fee_rate,
            tick_size,
            min_edge,
        },
    )
    .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let adjusted = apply_signal_adjustments(
        &baseline,
        &SignalSnapshot {
            sequence,
            obi,
            ofi: Some(ofi),
            realized_volatility,
            queue_pressure: Some(queue_pressure),
        },
        &QuoteSignalConfig {
            obi_reservation_weight: obi_weight,
            ofi_reservation_weight: ofi_weight,
            queue_reservation_weight: queue_weight,
            volatility_spread_weight,
            queue_size_weight: 0.0,
        },
    )
    .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let bid_price = (adjusted.bid_price / tick_size).floor() * tick_size;
    let ask_price = (adjusted.ask_price / tick_size).ceil() * tick_size;
    if !bid_price.is_finite()
        || !ask_price.is_finite()
        || bid_price >= ask_price
        || bid_price >= market.ask_price
        || ask_price <= market.bid_price
    {
        return Err(PyValueError::new_err("non-passive quantized quote"));
    }
    let mut result = std::collections::HashMap::new();
    result.insert("bid_price".to_owned(), bid_price);
    result.insert("ask_price".to_owned(), ask_price);
    result.insert("reservation_price".to_owned(), adjusted.reservation_price);
    result.insert("spread".to_owned(), adjusted.spread);
    result.insert(
        "bid_post_only".to_owned(),
        adjusted.bid_post_only as u8 as f64,
    );
    result.insert(
        "ask_post_only".to_owned(),
        adjusted.ask_post_only as u8 as f64,
    );
    result.insert("reduce_only".to_owned(), adjusted.reduce_only as u8 as f64);
    result.insert(
        "source_sequence".to_owned(),
        adjusted.source_sequence as f64,
    );
    result.insert("signal_sequence".to_owned(), sequence as f64);
    result.insert("signal_obi".to_owned(), obi);
    result.insert("signal_ofi".to_owned(), ofi);
    result.insert("signal_queue_pressure".to_owned(), queue_pressure);
    result.insert("signal_realized_volatility".to_owned(), realized_volatility);
    Ok(result)
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn compute_quote_plan_with_signals(
    instrument: &str,
    bid_price: f64,
    ask_price: f64,
    bid_size: f64,
    ask_size: f64,
    microprice: f64,
    imbalance: f64,
    sequence: u64,
    net_position: f64,
    mark_price: f64,
    max_abs_position: f64,
    gamma: f64,
    kappa: f64,
    volatility: f64,
    horizon_secs: f64,
    maker_fee_rate: f64,
    tick_size: f64,
    min_edge: f64,
    obi_weight: f64,
    ofi_weight: f64,
    queue_weight: f64,
    volatility_spread_weight: f64,
) -> PyResult<std::collections::HashMap<String, f64>> {
    let market = MarketSnapshot {
        instrument: instrument.to_owned(),
        bid_price,
        ask_price,
        bid_size,
        ask_size,
        microprice,
        imbalance,
        sequence,
        ts_event_ns: 0,
    };
    let inventory = InventorySnapshot {
        net_position,
        mark_price,
        max_abs_position,
    };
    let config = QuoteConfig {
        gamma,
        kappa,
        volatility,
        horizon_secs,
        maker_fee_rate,
        tick_size,
        min_edge,
    };
    let baseline = compute_quote_plan(&market, &inventory, &config)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let signals = SignalSnapshot {
        sequence,
        obi: imbalance,
        ofi: None,
        realized_volatility: volatility,
        queue_pressure: None,
    };
    let adjusted = apply_signal_adjustments(
        &baseline,
        &signals,
        &QuoteSignalConfig {
            obi_reservation_weight: obi_weight,
            ofi_reservation_weight: ofi_weight,
            queue_reservation_weight: queue_weight,
            volatility_spread_weight,
            queue_size_weight: 0.0,
        },
    )
    .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    let bid_price = (adjusted.bid_price / tick_size).floor() * tick_size;
    let ask_price = (adjusted.ask_price / tick_size).ceil() * tick_size;
    if !bid_price.is_finite()
        || !ask_price.is_finite()
        || bid_price >= ask_price
        || bid_price >= market.ask_price
        || ask_price <= market.bid_price
    {
        return Err(PyValueError::new_err("non-passive quantized quote"));
    }
    let mut result = std::collections::HashMap::new();
    result.insert("bid_price".to_owned(), bid_price);
    result.insert("ask_price".to_owned(), ask_price);
    result.insert("reservation_price".to_owned(), adjusted.reservation_price);
    result.insert("spread".to_owned(), adjusted.spread);
    result.insert(
        "bid_post_only".to_owned(),
        adjusted.bid_post_only as u8 as f64,
    );
    result.insert(
        "ask_post_only".to_owned(),
        adjusted.ask_post_only as u8 as f64,
    );
    result.insert("reduce_only".to_owned(), adjusted.reduce_only as u8 as f64);
    result.insert(
        "source_sequence".to_owned(),
        adjusted.source_sequence as f64,
    );
    Ok(result)
}

#[pyfunction]
fn replay_order_lifecycle(mode: &str, events: Vec<String>) -> PyResult<String> {
    let emergency = match mode {
        "normal" => false,
        "emergency" => true,
        _ => return Err(PyValueError::new_err("unknown lifecycle mode")),
    };
    let plan = OrderPlan {
        instrument: "BTCUSDT-PERP.BINANCE".to_owned(),
        side: if emergency {
            OrderSide::Sell
        } else {
            OrderSide::Buy
        },
        price: 100.0,
        quantity: 0.002,
        post_only: !emergency,
        reduce_only: emergency,
        source_sequence: 1,
    };
    let mut order = ManagedOrder::new("LATTICE-PY-1", plan)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    for event in events {
        let lifecycle_event = match event.as_str() {
            "submitted" => LifecycleEvent::Submitted,
            "accepted" => LifecycleEvent::Accepted,
            "partial_filled" => LifecycleEvent::PartiallyFilled { quantity: 0.001 },
            "filled" => LifecycleEvent::Filled {
                quantity: if order.remaining_quantity() < 0.002 {
                    order.remaining_quantity()
                } else {
                    0.002
                },
            },
            "cancel_requested" => LifecycleEvent::CancelRequested,
            "canceled" => LifecycleEvent::Canceled,
            "rejected" => LifecycleEvent::Rejected,
            _ => return Err(PyValueError::new_err("unknown lifecycle event")),
        };
        order
            .apply(lifecycle_event)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    }
    Ok(format!("{:?}", order.state()).to_lowercase())
}
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn admit_quote(
    instrument: &str,
    price: f64,
    quantity: f64,
    post_only: bool,
    reduce_only: bool,
    current_position: f64,
    pending_buy: f64,
    pending_sell: f64,
    mark_price: f64,
    max_gross_notional: f64,
    max_net_notional: f64,
    captured_spread_bps: f64,
    maker_fee_bps: f64,
    execution_price_deviation_bps: f64,
    adverse_selection_bps: f64,
) -> PyResult<String> {
    let order = OrderPlan {
        instrument: instrument.to_owned(),
        side: OrderSide::Buy,
        price,
        quantity,
        post_only,
        reduce_only,
        source_sequence: 0,
    };
    let exposure = ExposureInput {
        current_position,
        pending_buy,
        pending_sell,
        candidate_quantity: quantity,
        candidate_is_buy: true,
        mark_price,
        max_gross_notional,
        max_net_notional,
    };
    let economics = EconomicsInput {
        captured_spread_bps,
        maker_fee_bps,
        execution_price_deviation_bps,
        adverse_selection_bps,
    };
    match rust_admit_quote(&order, &exposure, &economics) {
        Ok(()) => Ok("allowed".to_owned()),
        Err(error) => Ok(match error {
            AdmissionError::NonMakerOrder => "non_maker_order",
            AdmissionError::RiskRejected => "risk_rejected",
            AdmissionError::EconomicsRejected => "economics_rejected",
        }
        .to_owned()),
    }
}
#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn evaluate_testnet_preflight(
    environment: &str,
    can_trade: bool,
    expected_position_mode: &str,
    actual_position_mode: &str,
    requested_symbols_available: bool,
    open_orders: usize,
    nonzero_positions: usize,
    metadata_valid: bool,
) -> PyResult<String> {
    let parse_mode = |value: &str| match value {
        "NETTING" => Ok(CorePositionMode::Netting),
        "HEDGE" => Ok(CorePositionMode::Hedge),
        _ => Err(PyValueError::new_err(
            "position mode must be NETTING or HEDGE",
        )),
    };
    let input = PreflightInput {
        environment: environment.to_owned(),
        can_trade,
        expected_position_mode: parse_mode(expected_position_mode)?,
        actual_position_mode: parse_mode(actual_position_mode)?,
        requested_symbols_available,
        open_orders,
        nonzero_positions,
        metadata_valid,
    };
    evaluate_preflight(&input)
        .map(|_| "allowed".to_owned())
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))
}

#[pyfunction]
fn reconcile_remote_snapshot(
    owner_token: &str,
    orders: Vec<(String, String)>,
    positions: Vec<(String, f64)>,
) -> PyResult<(usize, usize, usize, bool)> {
    let orders = orders
        .into_iter()
        .map(|(client_order_id, status)| RemoteOrder {
            client_order_id,
            status,
        })
        .collect::<Vec<_>>();
    let positions = positions
        .into_iter()
        .map(|(instrument, quantity)| RemotePosition {
            instrument,
            quantity,
        })
        .collect::<Vec<_>>();
    let result = reconcile(owner_token, &orders, &positions)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    Ok((
        result.owned_open_orders,
        result.foreign_orders,
        result.nonzero_positions,
        result.ready,
    ))
}
#[pyfunction]
fn apply_universe_transaction(
    current: Vec<String>,
    changes: Vec<(String, bool)>,
) -> PyResult<(usize, bool)> {
    let mut universe = Universe::new();
    for instrument in current {
        universe
            .add(&instrument, InstrumentState::Active)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    }
    let change_refs = changes
        .iter()
        .map(|(instrument, add)| (instrument.as_str(), *add))
        .collect::<Vec<_>>();
    let applied = universe.apply_transaction(&change_refs).is_ok();
    Ok((universe.len(), applied))
}
#[pyfunction]
fn remove_reconciled_instrument(
    instrument: &str,
    state: &str,
    owned_open_orders: usize,
    nonzero_positions: usize,
) -> PyResult<String> {
    let initial_state = match state {
        "active" => InstrumentState::Active,
        "draining" => InstrumentState::Draining,
        _ => return Err(PyValueError::new_err("unknown instrument state")),
    };
    let mut universe = Universe::new();
    universe
        .add(instrument, initial_state)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    match universe.remove_reconciled(instrument, owned_open_orders, nonzero_positions) {
        Ok(()) => Ok("removed".to_owned()),
        Err(UniverseError::MustDrainBeforeRemoval) => Ok("must_drain_before_removal".to_owned()),
        Err(UniverseError::OwnedOrdersRemain) => Ok("owned_orders_remain".to_owned()),
        Err(UniverseError::NonzeroPositionRemains) => Ok("nonzero_position_remains".to_owned()),
        Err(error) => Err(PyValueError::new_err(format!("{error:?}"))),
    }
}
#[pyfunction]
fn replay_flatten_tracker(
    target_quantity: f64,
    entry_fills: Vec<f64>,
    flatten_fills: Vec<f64>,
) -> PyResult<(f64, f64, bool)> {
    let entry_total: f64 = entry_fills.iter().sum();
    let flatten_total: f64 = flatten_fills.iter().sum();
    let mut tracker = FlattenTracker::new(target_quantity)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    for quantity in entry_fills {
        tracker
            .record_entry_fill(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    }
    for quantity in flatten_fills {
        tracker
            .record_flatten_submit(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
        tracker
            .record_flatten_fill(quantity)
            .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    }
    Ok((entry_total, flatten_total, tracker.is_flat()))
}

#[pyfunction]
fn projected_portfolio_exposure(
    inputs: Vec<(f64, f64, f64, f64, bool, f64)>,
    max_gross_notional: f64,
    max_net_notional: f64,
) -> PyResult<(String, f64, f64)> {
    let inputs = inputs
        .into_iter()
        .map(
            |(
                current_position,
                pending_buy,
                pending_sell,
                candidate_quantity,
                candidate_is_buy,
                mark_price,
            )| {
                PortfolioExposureInput {
                    current_position,
                    pending_buy,
                    pending_sell,
                    candidate_quantity,
                    candidate_is_buy,
                    mark_price,
                }
            },
        )
        .collect::<Vec<_>>();
    match check_projected_portfolio_exposure(&inputs, max_gross_notional, max_net_notional) {
        Ok(projected) => Ok((
            "allowed".to_owned(),
            projected.gross_notional,
            projected.net_notional,
        )),
        Err(error) => Ok((format!("{error:?}").to_lowercase(), 0.0, 0.0)),
    }
}

#[pyfunction]
#[allow(clippy::too_many_arguments)]
fn apply_glft_terminal_adjustment_py(
    instrument: String,
    bid_price: f64,
    ask_price: f64,
    reservation_price: f64,
    spread: f64,
    sequence: u64,
    inventory: f64,
    volatility: f64,
    enabled: bool,
    terminal_penalty: f64,
    terminal_time_ms: u64,
    current_time_ms: u64,
    penalty_function: String,
) -> PyResult<(f64, f64, f64, f64, bool)> {
    let penalty_function = match penalty_function.as_str() {
        "linear" => PenaltyFunction::Linear,
        "exponential" => PenaltyFunction::Exponential,
        "quadratic" => PenaltyFunction::Quadratic,
        _ => return Err(PyValueError::new_err("unknown GLFT penalty function")),
    };
    let baseline = lattice_core::QuotePlan {
        instrument,
        bid_price,
        ask_price,
        reservation_price,
        spread,
        bid_post_only: true,
        ask_post_only: true,
        reduce_only: false,
        source_sequence: sequence,
    };
    let config = GlftEnhancementConfig {
        enabled,
        terminal_penalty,
        terminal_time_ms,
        current_time_ms,
        penalty_function,
    };
    let adjusted = apply_glft_terminal_adjustment(&baseline, inventory, volatility, &config)
        .map_err(|error| PyValueError::new_err(format!("{error:?}")))?;
    Ok((
        adjusted.bid_price,
        adjusted.ask_price,
        adjusted.reservation_price,
        adjusted.spread,
        enabled,
    ))
}

#[pymodule]
fn lattice_py(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<PyFlattenTracker>()?;
    module.add_function(wrap_pyfunction!(build_signal_snapshot, module)?)?;
    module.add_function(wrap_pyfunction!(compute_upstream_as_quotes, module)?)?;
    module.add_function(wrap_pyfunction!(compute_signal_quote_plan, module)?)?;
    module.add_function(wrap_pyfunction!(compute_quote_plan_with_signals, module)?)?;
    module.add_function(wrap_pyfunction!(apply_glft_terminal_adjustment_py, module)?)?;
    module.add_function(wrap_pyfunction!(replay_order_lifecycle, module)?)?;
    module.add_function(wrap_pyfunction!(evaluate_testnet_preflight, module)?)?;
    module.add_function(wrap_pyfunction!(reconcile_remote_snapshot, module)?)?;
    module.add_function(wrap_pyfunction!(admit_quote, module)?)?;
    module.add_function(wrap_pyfunction!(projected_portfolio_exposure, module)?)?;
    module.add_function(wrap_pyfunction!(apply_universe_transaction, module)?)?;
    module.add_function(wrap_pyfunction!(remove_reconciled_instrument, module)?)?;
    module.add_function(wrap_pyfunction!(replay_flatten_tracker, module)?)?;
    Ok(())
}
