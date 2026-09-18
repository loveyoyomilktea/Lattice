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
    InvalidInput,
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

#[derive(Debug, Clone, PartialEq)]
pub struct PortfolioRiskInput {
    pub symbol: String,
    pub current_position: f64,
    pub pending_buy: f64,
    pub pending_sell: f64,
    pub candidate_quantity: f64,
    pub candidate_is_buy: bool,
    pub mark_price: f64,
    pub liquidity_notional: f64,
    pub volatility: f64,
    pub margin_rate: f64,
    pub correlation_weight: f64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct PortfolioRiskConfig {
    pub gross_budget: f64,
    pub net_budget: f64,
    pub pending_budget: f64,
    pub volatility_budget: f64,
    pub per_symbol_concentration_limit: f64,
    pub liquidity_fraction: f64,
    pub available_margin: f64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RiskDecisionReason {
    Allowed,
    GrossExceeded,
    NetExceeded,
    PendingExceeded,
    CorrelationExceeded,
    ConcentrationExceeded,
    VolatilityExceeded,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct RiskUtilization {
    pub gross: f64,
    pub net: f64,
    pub pending: f64,
    pub correlation: f64,
    pub concentration: f64,
    pub volatility: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct PortfolioRiskResult {
    pub decision: RiskDecisionReason,
    pub gross_notional: f64,
    pub net_notional: f64,
    pub pending_notional: f64,
    pub volatility_notional: f64,
    pub utilization: RiskUtilization,
    pub symbol_budgets: Vec<(String, f64)>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct QuotePermissionRequest {
    pub risk: PortfolioRiskInput,
    pub post_only: bool,
    pub reduce_only: bool,
    pub stationary_glft_overlay: Option<f64>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum QuotePermissionReason {
    Allowed,
    RiskRejected,
    ReduceOnlyAllowed,
    NonMaker,
}

#[derive(Debug, Clone, PartialEq)]
pub struct QuotePermission {
    pub allowed: bool,
    pub reason: QuotePermissionReason,
    pub stationary_glft_applied: bool,
    pub receipt: String,
}

pub fn admit_quote_permission(
    request: &QuotePermissionRequest,
    config: &PortfolioRiskConfig,
) -> Result<QuotePermission, RiskLimitError> {
    if !request.post_only {
        return Ok(QuotePermission {
            allowed: false,
            reason: QuotePermissionReason::NonMaker,
            stationary_glft_applied: false,
            receipt: "quote_permission:v1:rejected:non_maker".into(),
        });
    }
    if request
        .stationary_glft_overlay
        .is_some_and(|v| !v.is_finite() || v < 0.0)
    {
        return Err(RiskLimitError::InvalidInput);
    }
    let before =
        request.risk.current_position + request.risk.pending_buy - request.risk.pending_sell;
    let signed = if request.risk.candidate_is_buy {
        request.risk.candidate_quantity
    } else {
        -request.risk.candidate_quantity
    };
    let reducing = before != 0.0 && (before + signed).abs() < before.abs();
    let result = evaluate_portfolio_risk(std::slice::from_ref(&request.risk), config)?;
    let reason = if request.reduce_only && reducing {
        QuotePermissionReason::ReduceOnlyAllowed
    } else if result.decision == RiskDecisionReason::Allowed {
        QuotePermissionReason::Allowed
    } else {
        QuotePermissionReason::RiskRejected
    };
    let allowed = !matches!(
        reason,
        QuotePermissionReason::RiskRejected | QuotePermissionReason::NonMaker
    );
    let side = if request.risk.candidate_is_buy {
        "buy"
    } else {
        "sell"
    };
    let tag = match reason {
        QuotePermissionReason::Allowed => "allowed",
        QuotePermissionReason::ReduceOnlyAllowed => "reduce_only_allowed",
        QuotePermissionReason::RiskRejected => "risk_rejected",
        QuotePermissionReason::NonMaker => "non_maker",
    };
    Ok(QuotePermission {
        allowed,
        reason,
        stationary_glft_applied: request.stationary_glft_overlay.is_some(),
        receipt: format!(
            "quote_permission:v1:{tag}:{}:{side}:{}",
            request.risk.symbol, request.risk.candidate_quantity
        ),
    })
}

fn positive(v: f64) -> bool {
    v.is_finite() && v > 0.0
}

pub fn evaluate_portfolio_risk(
    inputs: &[PortfolioRiskInput],
    c: &PortfolioRiskConfig,
) -> Result<PortfolioRiskResult, RiskLimitError> {
    if inputs.is_empty()
        || !positive(c.gross_budget)
        || !positive(c.net_budget)
        || !positive(c.pending_budget)
        || !positive(c.volatility_budget)
        || !positive(c.available_margin)
        || !c.per_symbol_concentration_limit.is_finite()
        || c.per_symbol_concentration_limit <= 0.0
        || c.per_symbol_concentration_limit > 1.0
        || !c.liquidity_fraction.is_finite()
        || c.liquidity_fraction <= 0.0
        || c.liquidity_fraction > 1.0
    {
        return Err(RiskLimitError::InvalidInput);
    }
    let mut gross = 0.0;
    let mut net = 0.0;
    let mut pending = 0.0;
    let mut volatility = 0.0;
    let mut correlation = 0.0;
    let mut concentration: f64 = 0.0;
    let mut budgets = Vec::with_capacity(inputs.len());
    for i in inputs {
        if i.symbol.is_empty()
            || !i.mark_price.is_finite()
            || i.mark_price <= 0.0
            || !i.current_position.is_finite()
            || !i.pending_buy.is_finite()
            || i.pending_buy < 0.0
            || !i.pending_sell.is_finite()
            || i.pending_sell < 0.0
            || !i.candidate_quantity.is_finite()
            || i.candidate_quantity <= 0.0
            || !positive(i.liquidity_notional)
            || !i.volatility.is_finite()
            || i.volatility < 0.0
            || !positive(i.margin_rate)
            || !i.correlation_weight.is_finite()
            || i.correlation_weight < 0.0
            || i.correlation_weight > 1.0
        {
            return Err(RiskLimitError::InvalidInput);
        }
        let signed = if i.candidate_is_buy {
            i.candidate_quantity
        } else {
            -i.candidate_quantity
        };
        let position = i.current_position + i.pending_buy - i.pending_sell + signed;
        let g = (i.current_position.abs() + i.pending_buy + i.pending_sell + i.candidate_quantity)
            * i.mark_price;
        let p = (i.pending_buy + i.pending_sell + i.candidate_quantity) * i.mark_price;
        let budget = (i.liquidity_notional * c.liquidity_fraction)
            .min(c.gross_budget * c.per_symbol_concentration_limit)
            .min(c.available_margin / i.margin_rate);
        if !positive(budget) || !g.is_finite() || !p.is_finite() {
            return Err(RiskLimitError::InvalidInput);
        }
        concentration = concentration.max(g / budget);
        gross += g;
        net += position * i.mark_price;
        pending += p;
        volatility += g * i.volatility;
        correlation += g * i.correlation_weight;
        budgets.push((i.symbol.clone(), budget));
    }
    if !gross.is_finite()
        || !net.is_finite()
        || !pending.is_finite()
        || !volatility.is_finite()
        || !correlation.is_finite()
    {
        return Err(RiskLimitError::InvalidInput);
    }
    let u = RiskUtilization {
        gross: gross / c.gross_budget,
        net: net.abs() / c.net_budget,
        pending: pending / c.pending_budget,
        correlation: correlation / c.gross_budget,
        concentration,
        volatility: volatility / c.volatility_budget,
    };
    let decision = if u.gross > 1.0 + 1e-12 {
        RiskDecisionReason::GrossExceeded
    } else if u.net > 1.0 + 1e-12 {
        RiskDecisionReason::NetExceeded
    } else if u.pending > 1.0 + 1e-12 {
        RiskDecisionReason::PendingExceeded
    } else if u.correlation > 1.0 + 1e-12 {
        RiskDecisionReason::CorrelationExceeded
    } else if u.concentration > 1.0 + 1e-12 {
        RiskDecisionReason::ConcentrationExceeded
    } else if u.volatility > 1.0 + 1e-12 {
        RiskDecisionReason::VolatilityExceeded
    } else {
        RiskDecisionReason::Allowed
    };
    Ok(PortfolioRiskResult {
        decision,
        gross_notional: gross,
        net_notional: net,
        pending_notional: pending,
        volatility_notional: volatility,
        utilization: u,
        symbol_budgets: budgets,
    })
}
