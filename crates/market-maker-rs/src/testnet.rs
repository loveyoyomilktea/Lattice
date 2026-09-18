#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PositionMode {
    Netting,
    Hedge,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PreflightInput {
    pub environment: String,
    pub can_trade: bool,
    pub expected_position_mode: PositionMode,
    pub actual_position_mode: PositionMode,
    pub requested_symbols_available: bool,
    pub open_orders: usize,
    pub nonzero_positions: usize,
    pub metadata_valid: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PreflightStatus {
    Allowed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PreflightError {
    WrongEnvironment,
    CannotTrade,
    HedgeModeMismatch,
    RequestedSymbolsUnavailable,
    OpenOrdersRemain,
    NonzeroPositionsRemain,
    InvalidMetadata,
}

pub fn evaluate_preflight(input: &PreflightInput) -> Result<PreflightStatus, PreflightError> {
    if input.environment != "TESTNET" {
        return Err(PreflightError::WrongEnvironment);
    }
    if !input.can_trade {
        return Err(PreflightError::CannotTrade);
    }
    if input.expected_position_mode != input.actual_position_mode {
        return Err(PreflightError::HedgeModeMismatch);
    }
    if !input.requested_symbols_available {
        return Err(PreflightError::RequestedSymbolsUnavailable);
    }
    if input.open_orders > 0 {
        return Err(PreflightError::OpenOrdersRemain);
    }
    if input.nonzero_positions > 0 {
        return Err(PreflightError::NonzeroPositionsRemain);
    }
    if !input.metadata_valid {
        return Err(PreflightError::InvalidMetadata);
    }
    Ok(PreflightStatus::Allowed)
}
