#[derive(Debug, Clone, Copy, PartialEq)]
pub enum MicrostructureError {
    InvalidPrice,
    InvalidSize,
    CrossedBook,
    NonFinite,
}

pub fn microprice(
    bid_price: f64,
    bid_size: f64,
    ask_price: f64,
    ask_size: f64,
) -> Result<f64, MicrostructureError> {
    validate_book(bid_price, bid_size, ask_price, ask_size)?;
    let denominator = bid_size + ask_size;
    let value = (bid_price * ask_size + ask_price * bid_size) / denominator;
    if value.is_finite() {
        Ok(value)
    } else {
        Err(MicrostructureError::NonFinite)
    }
}

pub fn imbalance(bid_size: f64, ask_size: f64) -> Result<f64, MicrostructureError> {
    if !bid_size.is_finite() || !ask_size.is_finite() {
        return Err(MicrostructureError::NonFinite);
    }
    if bid_size <= 0.0 || ask_size <= 0.0 {
        return Err(MicrostructureError::InvalidSize);
    }
    let value = (bid_size - ask_size) / (bid_size + ask_size);
    if value.is_finite() {
        Ok(value)
    } else {
        Err(MicrostructureError::NonFinite)
    }
}

fn validate_book(
    bid_price: f64,
    bid_size: f64,
    ask_price: f64,
    ask_size: f64,
) -> Result<(), MicrostructureError> {
    if !bid_price.is_finite() || !ask_price.is_finite() {
        return Err(MicrostructureError::NonFinite);
    }
    if bid_price <= 0.0 || ask_price <= 0.0 {
        return Err(MicrostructureError::InvalidPrice);
    }
    if bid_price >= ask_price {
        return Err(MicrostructureError::CrossedBook);
    }
    if !bid_size.is_finite() || !ask_size.is_finite() {
        return Err(MicrostructureError::NonFinite);
    }
    if bid_size <= 0.0 || ask_size <= 0.0 {
        return Err(MicrostructureError::InvalidSize);
    }
    Ok(())
}
