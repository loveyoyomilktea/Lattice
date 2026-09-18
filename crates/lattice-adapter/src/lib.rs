use market_maker_upstream::strategy::avellaneda_stoikov::calculate_optimal_quotes;
use rust_decimal::prelude::ToPrimitive;
use rust_decimal::Decimal;

#[derive(Debug, Clone, PartialEq)]
pub struct UpstreamQuote {
    pub bid: f64,
    pub ask: f64,
    pub post_only: bool,
    pub reduce_only: bool,
}

#[derive(Debug, Clone, PartialEq)]
pub enum AdapterError {
    NonFiniteInput(&'static str),
    DecimalConversion(&'static str),
    UpstreamRejected(String),
    NonFiniteOutput,
}

pub fn compute_upstream_as_quotes(
    mid_price: f64,
    inventory: f64,
    risk_aversion: f64,
    volatility: f64,
    time_to_terminal_ms: u64,
    order_intensity: f64,
) -> Result<UpstreamQuote, AdapterError> {
    let inputs = [
        (mid_price, "mid_price"),
        (inventory, "inventory"),
        (risk_aversion, "risk_aversion"),
        (volatility, "volatility"),
        (order_intensity, "order_intensity"),
    ];
    for (value, name) in inputs {
        if !value.is_finite() {
            return Err(AdapterError::NonFiniteInput(name));
        }
    }

    let mid_price = decimal(mid_price, "mid_price")?;
    let inventory = decimal(inventory, "inventory")?;
    let risk_aversion = decimal(risk_aversion, "risk_aversion")?;
    let volatility = decimal(volatility, "volatility")?;
    let order_intensity = decimal(order_intensity, "order_intensity")?;

    let (bid, ask) = calculate_optimal_quotes(
        mid_price,
        inventory,
        risk_aversion,
        volatility,
        time_to_terminal_ms,
        order_intensity,
    )
    .map_err(|error| AdapterError::UpstreamRejected(error.to_string()))?;

    let bid = bid.to_f64().ok_or(AdapterError::NonFiniteOutput)?;
    let ask = ask.to_f64().ok_or(AdapterError::NonFiniteOutput)?;
    if !bid.is_finite() || !ask.is_finite() || bid >= ask {
        return Err(AdapterError::NonFiniteOutput);
    }

    Ok(UpstreamQuote {
        bid,
        ask,
        post_only: true,
        reduce_only: false,
    })
}

fn decimal(value: f64, name: &'static str) -> Result<Decimal, AdapterError> {
    Decimal::from_f64_retain(value).ok_or(AdapterError::DecimalConversion(name))
}
