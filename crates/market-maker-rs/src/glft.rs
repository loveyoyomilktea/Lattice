//! Optional GLFT terminal-inventory enhancement over the A&S baseline.

use crate::QuotePlan;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PenaltyFunction {
    Linear,
    Exponential,
    Quadratic,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct GlftEnhancementConfig {
    pub enabled: bool,
    pub terminal_penalty: f64,
    pub terminal_time_ms: u64,
    pub current_time_ms: u64,
    pub penalty_function: PenaltyFunction,
}

impl Default for GlftEnhancementConfig {
    fn default() -> Self {
        Self {
            enabled: false,
            terminal_penalty: 0.0,
            terminal_time_ms: 0,
            current_time_ms: 0,
            penalty_function: PenaltyFunction::Linear,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GlftError {
    InvalidConfig,
    InvalidInput,
    InvalidQuote,
}

pub fn apply_glft_terminal_adjustment(
    baseline: &QuotePlan,
    inventory: f64,
    volatility: f64,
    config: &GlftEnhancementConfig,
) -> Result<QuotePlan, GlftError> {
    if !inventory.is_finite() || !volatility.is_finite() || volatility <= 0.0 {
        return Err(GlftError::InvalidInput);
    }
    if !baseline.bid_price.is_finite()
        || !baseline.ask_price.is_finite()
        || !baseline.reservation_price.is_finite()
        || baseline.bid_price >= baseline.ask_price
        || baseline.spread <= 0.0
    {
        return Err(GlftError::InvalidQuote);
    }
    if !config.terminal_penalty.is_finite() || config.terminal_penalty < 0.0 {
        return Err(GlftError::InvalidConfig);
    }
    if !config.enabled {
        return Ok(baseline.clone());
    }
    if config.terminal_time_ms == 0 || config.current_time_ms > config.terminal_time_ms {
        return Err(GlftError::InvalidConfig);
    }
    let remaining = config.terminal_time_ms - config.current_time_ms;
    let ratio = remaining as f64 / config.terminal_time_ms as f64;
    let factor = match config.penalty_function {
        PenaltyFunction::Linear => 1.0 - ratio,
        PenaltyFunction::Exponential => 1.0 - ratio + (ratio * ratio) / 2.0,
        PenaltyFunction::Quadratic => (1.0 - ratio).powi(2),
    };
    let adjustment = inventory * config.terminal_penalty * factor;
    let reservation_price = baseline.reservation_price - adjustment;
    let bid_price = baseline.bid_price - adjustment;
    let ask_price = baseline.ask_price - adjustment;
    if !reservation_price.is_finite()
        || !bid_price.is_finite()
        || !ask_price.is_finite()
        || bid_price <= 0.0
        || bid_price >= ask_price
    {
        return Err(GlftError::InvalidQuote);
    }
    Ok(QuotePlan {
        bid_price,
        ask_price,
        reservation_price,
        ..baseline.clone()
    })
}
