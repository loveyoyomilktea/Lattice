use std::f64::consts::LN_2;

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum SignalError {
    EmptyInput,
    InvalidBook,
    InvalidSequence,
    NonFinite,
    InvalidPrice,
    InvalidSize,
    InvalidQueue,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BookLevel {
    pub bid: f64,
    pub bid_size: f64,
    pub ask: f64,
    pub ask_size: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct BookSnapshot {
    pub levels: Vec<BookLevel>,
    pub sequence: u64,
    pub ts_event_ns: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct OfiEvent {
    pub previous: BookSnapshot,
    pub current: BookSnapshot,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TradeSide {
    SameSide,
    OppositeSide,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct QueueState {
    pub own_ahead: f64,
    pub same_side_depth: f64,
    pub opposite_depth: f64,
    pub recent_trade_qty: f64,
    pub recent_trade_side: TradeSide,
}

fn validate_level(level: &BookLevel) -> Result<(), SignalError> {
    if ![level.bid, level.ask].iter().all(|v| v.is_finite()) {
        return Err(SignalError::NonFinite);
    }
    if level.bid <= 0.0 || level.ask <= 0.0 {
        return Err(SignalError::InvalidPrice);
    }
    if level.bid >= level.ask {
        return Err(SignalError::InvalidBook);
    }
    if ![level.bid_size, level.ask_size]
        .iter()
        .all(|v| v.is_finite())
    {
        return Err(SignalError::NonFinite);
    }
    if level.bid_size <= 0.0 || level.ask_size <= 0.0 {
        return Err(SignalError::InvalidSize);
    }
    Ok(())
}

fn validate_snapshot(snapshot: &BookSnapshot) -> Result<(), SignalError> {
    if snapshot.levels.is_empty() {
        return Err(SignalError::EmptyInput);
    }
    for level in &snapshot.levels {
        validate_level(level)?;
    }
    Ok(())
}

/// Depth-weighted top-of-book imbalance. Near-touch levels receive higher weight.
pub fn compute_multi_level_obi(snapshot: &BookSnapshot) -> Result<f64, SignalError> {
    validate_snapshot(snapshot)?;
    let mut numerator = 0.0;
    let mut denominator = 0.0;
    for (index, level) in snapshot.levels.iter().enumerate() {
        let weight = 1.0 / (index as f64 + 1.0);
        numerator += weight * (level.bid_size - level.ask_size);
        denominator += weight * (level.bid_size + level.ask_size);
    }
    let value = numerator / denominator;
    if value.is_finite() {
        Ok(value.clamp(-1.0, 1.0))
    } else {
        Err(SignalError::NonFinite)
    }
}

/// Best-level OFI using the standard price-and-size event convention.
pub fn compute_ofi(events: &[OfiEvent]) -> Result<f64, SignalError> {
    if events.is_empty() {
        return Err(SignalError::EmptyInput);
    }
    let mut total = 0.0;
    for event in events {
        validate_snapshot(&event.previous)?;
        validate_snapshot(&event.current)?;
        if event.current.sequence <= event.previous.sequence
            || event.current.ts_event_ns < event.previous.ts_event_ns
        {
            return Err(SignalError::InvalidSequence);
        }
        let previous = event.previous.levels[0];
        let current = event.current.levels[0];
        let bid = if current.bid > previous.bid {
            current.bid_size
        } else if current.bid < previous.bid {
            -previous.bid_size
        } else {
            current.bid_size - previous.bid_size
        };
        let ask = if current.ask < previous.ask {
            current.ask_size
        } else if current.ask > previous.ask {
            -previous.ask_size
        } else {
            -(current.ask_size - previous.ask_size)
        };
        total += bid + ask;
    }
    if total.is_finite() {
        Ok(total)
    } else {
        Err(SignalError::NonFinite)
    }
}

pub fn compute_normalized_ofi(events: &[OfiEvent]) -> Result<f64, SignalError> {
    if events.is_empty() {
        return Err(SignalError::EmptyInput);
    }
    let mut total = 0.0;
    let mut reference_depth = 0.0;
    for event in events {
        let current = event
            .current
            .levels
            .first()
            .ok_or(SignalError::EmptyInput)?;
        total += compute_ofi(std::slice::from_ref(event))?;
        reference_depth += current.bid_size + current.ask_size;
    }
    if !reference_depth.is_finite() || reference_depth <= 0.0 || !total.is_finite() {
        return Err(SignalError::NonFinite);
    }
    Ok((total / reference_depth).clamp(-1.0, 1.0))
}

/// Annualization is intentionally not applied; this is event-window realized volatility.
pub fn compute_realized_volatility(prices: &[f64]) -> Result<f64, SignalError> {
    if prices.is_empty() {
        return Err(SignalError::EmptyInput);
    }
    if prices.iter().any(|p| !p.is_finite() || *p <= 0.0) {
        return Err(SignalError::InvalidPrice);
    }
    if prices.len() < 2 {
        return Ok(0.0);
    }
    let mut squared_returns = 0.0;
    for pair in prices.windows(2) {
        let log_return = (pair[1] / pair[0]).ln();
        squared_returns += log_return * log_return;
    }
    let value = (squared_returns / (prices.len() - 1) as f64).sqrt();
    if value.is_finite() {
        Ok(value)
    } else {
        Err(SignalError::NonFinite)
    }
}

/// Bounded queue-pressure proxy, not a full queue-position/fill-probability model.
pub fn compute_queue_pressure(state: &QueueState) -> Result<f64, SignalError> {
    let values = [
        state.own_ahead,
        state.same_side_depth,
        state.opposite_depth,
        state.recent_trade_qty,
    ];
    if values.iter().any(|v| !v.is_finite() || *v < 0.0)
        || state.same_side_depth == 0.0
        || state.opposite_depth == 0.0
        || state.own_ahead > state.same_side_depth
    {
        return Err(SignalError::InvalidQueue);
    }
    let queue_clearance = 1.0 - state.own_ahead / state.same_side_depth;
    let trade_direction = match state.recent_trade_side {
        TradeSide::SameSide => 1.0,
        TradeSide::OppositeSide => -1.0,
    };
    let flow = (state.recent_trade_qty / (state.recent_trade_qty + state.opposite_depth)).min(1.0);
    let value = (queue_clearance * 0.5 + trade_direction * flow * 0.5).clamp(-1.0, 1.0);
    if value.is_finite() {
        Ok(value)
    } else {
        Err(SignalError::NonFinite)
    }
}

#[allow(dead_code)]
fn _keep_lints_honest() -> f64 {
    LN_2
}

pub struct TradeEvent {
    pub quantity: f64,
    pub side: TradeSide,
}

pub fn compute_signed_trade_flow(events: &[TradeEvent]) -> Result<f64, SignalError> {
    if events.is_empty() {
        return Err(SignalError::EmptyInput);
    }
    let mut signed = 0.0;
    let mut total = 0.0;
    for event in events {
        if !event.quantity.is_finite() || event.quantity <= 0.0 {
            return Err(SignalError::InvalidSize);
        }
        total += event.quantity;
        signed += match event.side {
            TradeSide::SameSide => event.quantity,
            TradeSide::OppositeSide => -event.quantity,
        };
    }
    let result = signed / total;
    if result.is_finite() {
        Ok(result.clamp(-1.0, 1.0))
    } else {
        Err(SignalError::NonFinite)
    }
}

pub fn estimate_fill_probability(intensity: f64, horizon_secs: f64) -> Result<f64, SignalError> {
    if !intensity.is_finite() || !horizon_secs.is_finite() || intensity < 0.0 || horizon_secs < 0.0
    {
        return Err(SignalError::InvalidSize);
    }
    let probability = 1.0 - (-intensity * horizon_secs).exp();
    if probability.is_finite() {
        Ok(probability.clamp(0.0, 1.0))
    } else {
        Err(SignalError::NonFinite)
    }
}
#[derive(Debug, Clone, PartialEq)]
pub struct SignalInput {
    pub book: BookSnapshot,
    pub previous_book: Option<BookSnapshot>,
    pub prices: Vec<f64>,
    pub queue: Option<QueueState>,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct SignalSnapshot {
    pub sequence: u64,
    pub obi: f64,
    pub ofi: Option<f64>,
    pub realized_volatility: f64,
    pub queue_pressure: Option<f64>,
}

/// Combines the currently available signal primitives behind freshness and ordering gates.
pub fn build_signal_snapshot(
    input: &SignalInput,
    now_ns: u64,
    max_age_ns: u64,
) -> Result<SignalSnapshot, SignalError> {
    validate_snapshot(&input.book)?;
    if now_ns < input.book.ts_event_ns || now_ns - input.book.ts_event_ns > max_age_ns {
        return Err(SignalError::InvalidSequence);
    }
    let ofi = input
        .previous_book
        .as_ref()
        .map(|previous| {
            compute_normalized_ofi(&[OfiEvent {
                previous: previous.clone(),
                current: input.book.clone(),
            }])
        })
        .transpose()?;
    let queue_pressure = input
        .queue
        .as_ref()
        .map(compute_queue_pressure)
        .transpose()?;
    Ok(SignalSnapshot {
        sequence: input.book.sequence,
        obi: compute_multi_level_obi(&input.book)?,
        ofi,
        realized_volatility: compute_realized_volatility(&input.prices)?,
        queue_pressure,
    })
}
