#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ExposureInput {
    pub current_position: f64,
    pub pending_buy: f64,
    pub pending_sell: f64,
    pub candidate_quantity: f64,
    pub candidate_is_buy: bool,
    pub mark_price: f64,
    pub max_gross_notional: f64,
    pub max_net_notional: f64,
}

/// One instrument's contribution to a portfolio-level projected exposure.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PortfolioExposureInput {
    pub current_position: f64,
    pub pending_buy: f64,
    pub pending_sell: f64,
    pub candidate_quantity: f64,
    pub candidate_is_buy: bool,
    pub mark_price: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ProjectedPortfolioExposure {
    pub gross_notional: f64,
    pub net_notional: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RiskLimitError {
    InvalidMark,
    InvalidQuantity,
    InvalidLimit,
    GrossNotionalExceeded,
    NetNotionalExceeded,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct ProjectedExposure {
    pub projected_position: f64,
    pub projected_gross_notional: f64,
    pub projected_net_notional: f64,
}

pub fn check_projected_exposure(
    input: &ExposureInput,
) -> Result<ProjectedExposure, RiskLimitError> {
    if !input.mark_price.is_finite() || input.mark_price <= 0.0 {
        return Err(RiskLimitError::InvalidMark);
    }
    if !input.max_gross_notional.is_finite()
        || !input.max_net_notional.is_finite()
        || input.max_gross_notional <= 0.0
        || input.max_net_notional <= 0.0
    {
        return Err(RiskLimitError::InvalidLimit);
    }
    if !input.current_position.is_finite()
        || !input.pending_buy.is_finite()
        || !input.pending_sell.is_finite()
        || !input.candidate_quantity.is_finite()
        || input.pending_buy < 0.0
        || input.pending_sell < 0.0
        || input.candidate_quantity <= 0.0
    {
        return Err(RiskLimitError::InvalidQuantity);
    }

    let candidate_signed = if input.candidate_is_buy {
        input.candidate_quantity
    } else {
        -input.candidate_quantity
    };
    let projected_position =
        input.current_position + input.pending_buy - input.pending_sell + candidate_signed;
    let projected_gross_notional = (input.current_position.abs()
        + input.pending_buy
        + input.pending_sell
        + input.candidate_quantity)
        * input.mark_price;
    let projected_net_notional = projected_position.abs() * input.mark_price;

    if projected_gross_notional > input.max_gross_notional + 1e-12 {
        return Err(RiskLimitError::GrossNotionalExceeded);
    }
    if projected_net_notional > input.max_net_notional + 1e-12 {
        return Err(RiskLimitError::NetNotionalExceeded);
    }
    Ok(ProjectedExposure {
        projected_position,
        projected_gross_notional,
        projected_net_notional,
    })
}

/// Check the combined projected gross and signed net notional of all instruments.
///
/// Gross is additive across instruments and therefore cannot be offset by a hedge;
/// net is the signed mark-to-market sum and may be offset across instruments.
pub fn check_projected_portfolio_exposure(
    inputs: &[PortfolioExposureInput],
    max_gross_notional: f64,
    max_net_notional: f64,
) -> Result<ProjectedPortfolioExposure, RiskLimitError> {
    if inputs.is_empty()
        || !max_gross_notional.is_finite()
        || !max_net_notional.is_finite()
        || max_gross_notional <= 0.0
        || max_net_notional <= 0.0
    {
        return Err(RiskLimitError::InvalidLimit);
    }
    let mut gross_notional = 0.0;
    let mut net_notional = 0.0;
    for input in inputs {
        if !input.mark_price.is_finite() || input.mark_price <= 0.0 {
            return Err(RiskLimitError::InvalidMark);
        }
        if !input.current_position.is_finite()
            || !input.pending_buy.is_finite()
            || !input.pending_sell.is_finite()
            || !input.candidate_quantity.is_finite()
            || input.pending_buy < 0.0
            || input.pending_sell < 0.0
            || input.candidate_quantity <= 0.0
        {
            return Err(RiskLimitError::InvalidQuantity);
        }
        let candidate_signed = if input.candidate_is_buy {
            input.candidate_quantity
        } else {
            -input.candidate_quantity
        };
        let projected_position =
            input.current_position + input.pending_buy - input.pending_sell + candidate_signed;
        gross_notional += (input.current_position.abs()
            + input.pending_buy
            + input.pending_sell
            + input.candidate_quantity)
            * input.mark_price;
        net_notional += projected_position * input.mark_price;
        if !gross_notional.is_finite() || !net_notional.is_finite() {
            return Err(RiskLimitError::InvalidQuantity);
        }
    }
    if gross_notional > max_gross_notional + 1e-12 {
        return Err(RiskLimitError::GrossNotionalExceeded);
    }
    if net_notional.abs() > max_net_notional + 1e-12 {
        return Err(RiskLimitError::NetNotionalExceeded);
    }
    Ok(ProjectedPortfolioExposure {
        gross_notional,
        net_notional,
    })
}
