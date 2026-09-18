#[derive(Debug, Clone, PartialEq)]
pub struct RemoteOrder {
    pub client_order_id: String,
    pub status: String,
}

#[derive(Debug, Clone, PartialEq)]
pub struct RemotePosition {
    pub instrument: String,
    pub quantity: f64,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReconciliationResult {
    pub owned_open_orders: usize,
    pub foreign_orders: usize,
    pub nonzero_positions: usize,
    pub ready: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ReconciliationError {
    InvalidOrderStatus,
    InvalidPosition,
    InvalidOwnerToken,
    PositionModeMismatch,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PositionMode {
    Netting,
    Hedge,
}

pub fn reconcile(
    owner_token: &str,
    orders: &[RemoteOrder],
    positions: &[RemotePosition],
) -> Result<ReconciliationResult, ReconciliationError> {
    reconcile_with_mode(
        owner_token,
        PositionMode::Netting,
        PositionMode::Netting,
        orders,
        positions,
    )
}

pub fn reconcile_with_mode(
    owner_token: &str,
    expected_mode: PositionMode,
    actual_mode: PositionMode,
    orders: &[RemoteOrder],
    positions: &[RemotePosition],
) -> Result<ReconciliationResult, ReconciliationError> {
    if expected_mode != actual_mode {
        return Err(ReconciliationError::PositionModeMismatch);
    }
    if owner_token.is_empty() {
        return Err(ReconciliationError::InvalidOwnerToken);
    }

    let mut owned_open_orders = 0;
    let mut foreign_orders = 0;
    for order in orders {
        if !matches!(
            order.status.as_str(),
            "NEW" | "PARTIALLY_FILLED" | "PENDING_CANCEL"
        ) {
            return Err(ReconciliationError::InvalidOrderStatus);
        }
        if order.client_order_id.starts_with(owner_token) {
            owned_open_orders += 1;
        } else {
            foreign_orders += 1;
        }
    }

    let mut nonzero_positions = 0;
    for position in positions {
        if !position.quantity.is_finite() {
            return Err(ReconciliationError::InvalidPosition);
        }
        if position.quantity.abs() > 1e-12 {
            nonzero_positions += 1;
        }
    }

    Ok(ReconciliationResult {
        owned_open_orders,
        foreign_orders,
        nonzero_positions,
        ready: foreign_orders == 0 && nonzero_positions == 0,
    })
}
