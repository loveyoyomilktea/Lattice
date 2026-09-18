use crate::signals::SignalSnapshot;
use crate::{QuoteError, QuotePlan};

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct QuoteSignalConfig {
    pub obi_reservation_weight: f64,
    pub ofi_reservation_weight: f64,
    pub queue_reservation_weight: f64,
    pub volatility_spread_weight: f64,
    pub queue_size_weight: f64,
}

impl Default for QuoteSignalConfig {
    fn default() -> Self {
        Self {
            obi_reservation_weight: 0.0,
            ofi_reservation_weight: 0.0,
            queue_reservation_weight: 0.0,
            volatility_spread_weight: 0.0,
            queue_size_weight: 0.0,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum QuoteSignalError {
    InvalidConfig,
    SequenceMismatch,
    NonFiniteSignal,
    InvalidQuote,
}

pub fn apply_signal_adjustments(
    baseline: &QuotePlan,
    signals: &SignalSnapshot,
    config: &QuoteSignalConfig,
) -> Result<QuotePlan, QuoteSignalError> {
    if ![
        config.obi_reservation_weight,
        config.ofi_reservation_weight,
        config.queue_reservation_weight,
        config.volatility_spread_weight,
        config.queue_size_weight,
    ]
    .iter()
    .all(|value| value.is_finite())
        || signals.sequence != baseline.source_sequence
    {
        return Err(if signals.sequence != baseline.source_sequence {
            QuoteSignalError::SequenceMismatch
        } else {
            QuoteSignalError::InvalidConfig
        });
    }
    if ![
        signals.obi,
        signals.realized_volatility,
        baseline.bid_price,
        baseline.ask_price,
        baseline.reservation_price,
        baseline.spread,
    ]
    .iter()
    .all(|value| value.is_finite())
        || signals.ofi.is_some_and(|value| !value.is_finite())
        || signals
            .queue_pressure
            .is_some_and(|value| !value.is_finite())
    {
        return Err(QuoteSignalError::NonFiniteSignal);
    }
    if baseline.bid_price >= baseline.ask_price || baseline.spread <= 0.0 {
        return Err(QuoteSignalError::InvalidQuote);
    }
    let ofi = signals.ofi.unwrap_or(0.0);
    let queue = signals.queue_pressure.unwrap_or(0.0);
    let reservation_shift = config.obi_reservation_weight * signals.obi
        + config.ofi_reservation_weight * ofi
        + config.queue_reservation_weight * queue;
    let spread_multiplier = 1.0 + config.volatility_spread_weight * signals.realized_volatility;
    if !reservation_shift.is_finite() || !spread_multiplier.is_finite() || spread_multiplier <= 0.0
    {
        return Err(QuoteSignalError::NonFiniteSignal);
    }
    let reservation_price = baseline.reservation_price + reservation_shift;
    let spread = baseline.spread * spread_multiplier;
    let half_spread = spread / 2.0;
    Ok(QuotePlan {
        bid_price: reservation_price - half_spread,
        ask_price: reservation_price + half_spread,
        reservation_price,
        spread,
        ..baseline.clone()
    })
}

#[allow(dead_code)]
fn _quote_error_type_is_not_part_of_the_signal_api(_: QuoteError) {}
