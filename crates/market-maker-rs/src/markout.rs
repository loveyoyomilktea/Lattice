#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MarkoutSide {
    Buy,
    Sell,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MarkoutError {
    NonFinite,
    NonPositivePrice,
}

pub fn adverse_selection_bps(
    side: MarkoutSide,
    fill_price: f64,
    reference_price: f64,
) -> Result<f64, MarkoutError> {
    if !fill_price.is_finite() || !reference_price.is_finite() {
        return Err(MarkoutError::NonFinite);
    }
    if fill_price <= 0.0 || reference_price <= 0.0 {
        return Err(MarkoutError::NonPositivePrice);
    }
    let unfavorable_move = match side {
        MarkoutSide::Buy => (fill_price - reference_price).max(0.0),
        MarkoutSide::Sell => (reference_price - fill_price).max(0.0),
    };
    Ok(unfavorable_move / fill_price * 10_000.0)
}
