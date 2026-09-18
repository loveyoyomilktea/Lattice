#[derive(Debug, Clone, Copy, PartialEq)]
pub struct EconomicsInput {
    pub captured_spread_bps: f64,
    pub maker_fee_bps: f64,
    pub execution_price_deviation_bps: f64,
    pub adverse_selection_bps: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct EconomicsResult {
    pub captured_spread_bps: f64,
    pub maker_fee_bps: f64,
    pub execution_price_deviation_bps: f64,
    pub adverse_selection_bps: f64,
    pub net_edge_bps: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EconomicsError {
    NonFinite,
    NegativeCost,
    NonPositiveNetEdge,
}

pub fn calculate_net_edge(input: &EconomicsInput) -> Result<EconomicsResult, EconomicsError> {
    let values = [
        input.captured_spread_bps,
        input.maker_fee_bps,
        input.execution_price_deviation_bps,
        input.adverse_selection_bps,
    ];
    if values.iter().any(|value| !value.is_finite()) {
        return Err(EconomicsError::NonFinite);
    }
    if input.captured_spread_bps < 0.0
        || input.maker_fee_bps < 0.0
        || input.execution_price_deviation_bps < 0.0
        || input.adverse_selection_bps < 0.0
    {
        return Err(EconomicsError::NegativeCost);
    }
    let net_edge_bps = input.captured_spread_bps
        - input.maker_fee_bps
        - input.execution_price_deviation_bps
        - input.adverse_selection_bps;
    if net_edge_bps <= 0.0 {
        return Err(EconomicsError::NonPositiveNetEdge);
    }
    Ok(EconomicsResult {
        captured_spread_bps: input.captured_spread_bps,
        maker_fee_bps: input.maker_fee_bps,
        execution_price_deviation_bps: input.execution_price_deviation_bps,
        adverse_selection_bps: input.adverse_selection_bps,
        net_edge_bps,
    })
}
