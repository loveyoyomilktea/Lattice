//! Read-only projections over the native quantity and MMRS risk owners.
//! No execution permission, order state, ledger, price generation or risk math.
use lattice_adapter::maker_inventory::{
    self, InventoryConfig, InventoryState, MidPrice, NetPositionBase, SideStatus,
};
use lattice_adapter::maker_ladder::{self, LadderConfig, LadderLevel, PricedLevel, Side};
use market_maker_rs::multi_underlying::MultiUnderlyingManager;
use market_maker_rs::risk::portfolio::{
    AssetId, CorrelationMatrix, PortfolioPosition, PortfolioRiskCalculator,
};
use market_maker_rs::risk::RiskLimits;
use market_maker_rs::Decimal;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use std::collections::HashMap;

fn invalid(message: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(message.to_string())
}
fn decimal(field: &str, value: &str) -> PyResult<Decimal> {
    value
        .parse::<Decimal>()
        .map_err(|e| invalid(format!("{field}={value:?}: invalid Decimal: {e}")))
}
fn decimals(field: &str, values: &[String]) -> PyResult<Vec<Decimal>> {
    values
        .iter()
        .enumerate()
        .map(|(i, v)| decimal(&format!("{field}[{i}]"), v))
        .collect()
}
fn positive(field: &str, value: Decimal) -> PyResult<Decimal> {
    if value <= Decimal::ZERO {
        return Err(invalid(format!("{field} must be strictly positive")));
    }
    Ok(value)
}
fn strings(values: &[Decimal]) -> Vec<String> {
    values.iter().map(ToString::to_string).collect()
}
fn levels_dict<'py>(py: Python<'py>, levels: Vec<LadderLevel>) -> PyResult<Bound<'py, PyList>> {
    let result = PyList::empty(py);
    for level in levels {
        let item = PyDict::new(py);
        item.set_item("side", format!("{:?}", level.side))?;
        item.set_item("level", level.level)?;
        item.set_item("price", level.price.to_string())?;
        item.set_item("quantity", level.quantity.to_string())?;
        item.set_item("notional", level.notional.to_string())?;
        result.append(item)?;
    }
    Ok(result)
}

/// Baseline quote budgets are per level; prices are supplied by the price owner.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn netting_quantity(
    py: Python<'_>,
    q: String,
    mid: String,
    allocation: String,
    occupied: String,
    vpin_scale: String,
    strong_pause: bool,
    all_cancel: bool,
    q_eff: String,
    raw_z_obi: String,
    raw_z_ofi: String,
    predicted_direction: String,
    size_boost: String,
    min_notional: String,
    baseline: Vec<String>,
    prices_bid: Vec<String>,
    prices_ask: Vec<String>,
    weights: Vec<String>,
    step: String,
    min_quantity: String,
) -> PyResult<Py<PyAny>> {
    let n = baseline.len();
    if n == 0 || prices_bid.len() != n || prices_ask.len() != n || weights.len() != n {
        return Err(invalid(
            "baseline, prices_bid, prices_ask and weights must have equal nonzero lengths",
        ));
    }
    let config = InventoryConfig {
        size_boost: decimal("size_boost", &size_boost)?,
        min_notional: decimal("min_notional", &min_notional)?,
    };
    let state = InventoryState {
        q: NetPositionBase(decimal("q", &q)?),
        mid: MidPrice(decimal("mid", &mid)?),
        q_eff: NetPositionBase(decimal("q_eff", &q_eff)?),
        raw_z_obi: decimal("raw_z_obi", &raw_z_obi)?,
        raw_z_ofi: decimal("raw_z_ofi", &raw_z_ofi)?,
        predicted_direction: decimal("predicted_direction", &predicted_direction)?,
        occupied_notional: decimal("occupied", &occupied)?,
        allocation: decimal("allocation", &allocation)?,
        vpin_scale: decimal("vpin_scale", &vpin_scale)?,
        strong_pause,
        all_cancel,
    };
    let baseline = decimals("baseline", &baseline)?;
    let bids = decimals("prices_bid", &prices_bid)?;
    let asks = decimals("prices_ask", &prices_ask)?;
    let weights = decimals("weights", &weights)?;
    maker_ladder::validate_baseline_weights(&baseline, &weights)
        .map_err(|e| invalid(format!("netting_quantity: {e}")))?;
    let step = positive("step", decimal("step", &step)?)?;
    let min_quantity = positive("min_quantity", decimal("min_quantity", &min_quantity)?)?;
    for (field, values) in [
        ("prices_bid", &bids),
        ("prices_ask", &asks),
        ("weights", &weights),
    ] {
        for (i, value) in values.iter().enumerate() {
            positive(&format!("{field}[{i}]"), *value)?;
        }
    }
    let context = format!(
        "q={q} q_eff={q_eff} mid={mid} allocation={allocation} occupied={occupied} raw_z_obi={raw_z_obi} raw_z_ofi={raw_z_ofi} predicted_direction={predicted_direction} size_boost={size_boost}"
    );
    let decision = maker_inventory::decide(&config, &state, &baseline, &baseline)
        .map_err(|e| invalid(format!("{context}: {e}")))?;
    let provenance = format!(
        "{context} raw_scale={} min_scale={} k={} intent={:?}",
        decision.raw_scale, decision.min_scale, decision.scale, decision.intent
    );
    let ladder = |side: Side,
                  status: SideStatus,
                  budgets: &[Decimal],
                  prices: &[Decimal]|
     -> PyResult<Vec<LadderLevel>> {
        if status != SideStatus::Active {
            return Ok(Vec::new());
        }
        // Preserve the inventory owner's exact level caps through venue flooring.
        maker_ladder::build_ladder_with_budgets(
            &LadderConfig {
                symbol: "NETTING".into(),
                side,
                // Explicit-budget native entry point derives this from budgets.
                side_budget: Decimal::ZERO,
                step_size: step,
                min_quantity,
                min_notional: config.min_notional,
                levels: prices
                    .iter()
                    .zip(&weights)
                    .map(|(price, weight)| PricedLevel {
                        price: *price,
                        weight: *weight,
                    })
                    .collect(),
            },
            budgets,
        )
        .map_err(|e| invalid(format!("{provenance}: {e}")))
    };
    // Both sides succeed before any result is exposed (atomic floor failure).
    let buy_levels = ladder(Side::Bid, decision.buy_status, &decision.buy_budgets, &bids)?;
    let sell_levels = ladder(
        Side::Ask,
        decision.sell_status,
        &decision.sell_budgets,
        &asks,
    )?;
    let out = PyDict::new(py);
    out.set_item("buy_budgets", strings(&decision.buy_budgets))?;
    out.set_item("sell_budgets", strings(&decision.sell_budgets))?;
    out.set_item("buy_status", format!("{:?}", decision.buy_status))?;
    out.set_item("sell_status", format!("{:?}", decision.sell_status))?;
    out.set_item("intent", format!("{:?}", decision.intent))?;
    out.set_item(
        "normalized_inventory",
        decision.normalized_inventory.to_string(),
    )?;
    out.set_item("utilization", decision.utilization.to_string())?;
    out.set_item("raw_scale", decision.raw_scale.to_string())?;
    out.set_item("min_scale", decision.min_scale.to_string())?;
    out.set_item("k", decision.scale.to_string())?;
    out.set_item("buy_levels", levels_dict(py, buy_levels)?)?;
    out.set_item("sell_levels", levels_dict(py, sell_levels)?)?;
    Ok(out.into_any().unbind())
}

/// Strictly positive observed sigmas: deliberately disallow MMRS proxy fallback.
#[pyfunction]
pub fn netting_allocations(total_capital: String, sigmas: Vec<String>) -> PyResult<Vec<String>> {
    let capital = positive("total_capital", decimal("total_capital", &total_capital)?)?;
    let sigmas = decimals("sigmas", &sigmas)?;
    if sigmas.is_empty() {
        return Err(invalid("sigmas must not be empty"));
    }
    for (i, sigma) in sigmas.iter().enumerate() {
        positive(&format!("sigmas[{i}]"), *sigma)?;
    }
    MultiUnderlyingManager::inverse_volatility_allocations_checked(capital, &sigmas)
        .map(|values| strings(&values))
        .map_err(|e| invalid(format!("netting_allocations: {e}")))
}

/// Positions and pending endpoints must use the same exposure units, not mixed base quantities.
#[pyfunction]
#[allow(clippy::too_many_arguments)]
pub fn netting_portfolio_risk(
    py: Python<'_>,
    names: Vec<String>,
    positions: Vec<String>,
    vols: Vec<String>,
    rows: Vec<Vec<String>>,
    sample_count: usize,
    ts: u64,
    now: u64,
    max_age: u64,
    buy_pending: Vec<String>,
    sell_pending: Vec<String>,
    equity: String,
    gross_fraction: String,
    net_fraction: String,
    delta_fraction: String,
    risk_fraction: String,
    allocations: Vec<String>,
) -> PyResult<Py<PyAny>> {
    let n = names.len();
    if n == 0
        || [
            positions.len(),
            vols.len(),
            buy_pending.len(),
            sell_pending.len(),
        ]
        .iter()
        .any(|len| *len != n)
    {
        return Err(invalid(
            "names, positions, vols, buy_pending and sell_pending must have equal nonzero lengths",
        ));
    }
    let assets: Vec<AssetId> = names.into_iter().map(AssetId::new).collect();
    let positions = decimals("positions", &positions)?;
    let vols = decimals("vols", &vols)?;
    let buy = decimals("buy_pending", &buy_pending)?;
    let sell = decimals("sell_pending", &sell_pending)?;
    let rows = rows
        .iter()
        .enumerate()
        .map(|(i, row)| decimals(&format!("rows[{i}]"), row))
        .collect::<PyResult<Vec<_>>>()?;
    let error = |e| {
        invalid(format!(
            "netting_portfolio_risk ts={ts} now={now} max_age={max_age}: {e}"
        ))
    };
    let matrix = CorrelationMatrix::from_checked_snapshot(assets.clone(), rows, sample_count, ts)
        .map_err(&error)?;
    let calculator = PortfolioRiskCalculator::new(matrix);
    let mut portfolio = PortfolioPosition::new();
    let mut pending = HashMap::new();
    for (i, asset) in assets.iter().enumerate() {
        portfolio.set_position(asset.clone(), positions[i], vols[i]);
        pending.insert(asset.clone(), (buy[i], sell[i]));
    }
    let variance = calculator
        .checked_portfolio_variance(&portfolio, now, max_age)
        .map_err(&error)?;
    let volatility = calculator
        .checked_portfolio_volatility(&portfolio, now, max_age)
        .map_err(&error)?;
    let upper = calculator
        .checked_pending_volatility_upper_bound(&portfolio, &pending, now, max_age)
        .map_err(&error)?;
    let exposure = calculator
        .checked_exposure_bounds(&portfolio, &pending, now, max_age)
        .map_err(&error)?;
    let admission = calculator
        .check_budget_admission(
            decimal("equity", &equity)?,
            decimal("gross_fraction", &gross_fraction)?,
            decimal("net_fraction", &net_fraction)?,
            decimal("delta_fraction", &delta_fraction)?,
            decimal("risk_fraction", &risk_fraction)?,
            &positions
                .iter()
                .map(|value| value.abs())
                .collect::<Vec<_>>(),
            &buy,
            &sell,
            &decimals("allocations", &allocations)?,
            exposure.clone(),
            upper,
        )
        .map_err(&error)?;
    let out = PyDict::new(py);
    out.set_item("admitted", admission.admitted)?;
    out.set_item(
        "gross_exposure_upper_bound",
        exposure.gross_exposure_upper_bound.to_string(),
    )?;
    out.set_item(
        "net_exposure_upper_bound",
        exposure.net_exposure_upper_bound.to_string(),
    )?;
    out.set_item("variance", variance.to_string())?;
    out.set_item("volatility", volatility.to_string())?;
    out.set_item("pending_volatility_upper_bound", upper.to_string())?;
    out.set_item("timestamp_ms", ts)?;
    out.set_item("sample_count", sample_count)?;
    Ok(out.into_any().unbind())
}

/// Per-order MMRS limits only; this does not reserve capacity or admit a portfolio.
#[pyfunction]
pub fn netting_check_order(
    max_position: String,
    max_notional: String,
    scaling_factor: String,
    current_position: String,
    order_size: String,
    price: String,
) -> PyResult<bool> {
    let error = |e| invalid(format!("netting_check_order: {e}"));
    let limits = RiskLimits::new(
        decimal("max_position", &max_position)?,
        decimal("max_notional", &max_notional)?,
        decimal("scaling_factor", &scaling_factor)?,
    )
    .map_err(&error)?;
    let current = decimal("current_position", &current_position)?;
    let order = decimal("order_size", &order_size)?;
    let price = decimal("price", &price)?;
    // MMRS's legacy per-order owner uses panicking Decimal operators. Keep
    // malformed/extreme inputs at the ValueError boundary without duplicating math.
    std::panic::catch_unwind(|| limits.check_order(current, order, price))
        .map_err(|_| invalid("netting_check_order: native Decimal arithmetic overflow"))?
        .map_err(error)
}

/// Cumulative reduce-only capacity from the original MMRS risk owner.
#[pyfunction]
pub fn netting_reduce_capacity(
    current: String,
    candidate: String,
    pending: String,
) -> PyResult<bool> {
    RiskLimits::check_reduce_only_capacity(
        decimal("current", &current)?,
        decimal("candidate", &candidate)?,
        decimal("pending", &pending)?,
    )
    .map_err(invalid)
}
