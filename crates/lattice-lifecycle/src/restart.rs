use crate::{LifecycleError, LifecycleState, ManagedOrderSnapshot};
use lattice_core::{OrderPlan, OrderSide};

const VERSION: &str = "LATTICE1";

pub fn encode_snapshot(snapshot: &ManagedOrderSnapshot) -> Result<String, LifecycleError> {
    if snapshot.client_order_id.contains('|') || snapshot.plan.instrument.contains('|') {
        return Err(LifecycleError::SnapshotMalformed);
    }
    let side = match snapshot.plan.side {
        OrderSide::Buy => "B",
        OrderSide::Sell => "S",
    };
    let state = match snapshot.state {
        LifecycleState::PendingSubmit => "pending_submit",
        LifecycleState::Submitted => "submitted",
        LifecycleState::Accepted => "accepted",
        LifecycleState::PartiallyFilled => "partially_filled",
        LifecycleState::PendingCancel => "pending_cancel",
        LifecycleState::Canceled => "canceled",
        LifecycleState::Filled => "filled",
        LifecycleState::Rejected => "rejected",
    };
    let values = [
        snapshot.plan.price,
        snapshot.plan.quantity,
        snapshot.filled_quantity,
    ];
    if values
        .iter()
        .any(|value| !value.is_finite() || *value < 0.0)
    {
        return Err(LifecycleError::SnapshotMalformed);
    }
    Ok(format!(
        "{VERSION}|{}|{}|{side}|{}|{}|{}|{}|{}|{state}|{}",
        snapshot.client_order_id,
        snapshot.plan.instrument,
        snapshot.plan.price,
        snapshot.plan.quantity,
        u8::from(snapshot.plan.post_only),
        u8::from(snapshot.plan.reduce_only),
        snapshot.plan.source_sequence,
        snapshot.filled_quantity,
    ))
}

pub fn decode_snapshot(encoded: &str) -> Result<ManagedOrderSnapshot, LifecycleError> {
    let fields: Vec<&str> = encoded.split('|').collect();
    if fields.len() != 11 || fields[0] != VERSION {
        return Err(LifecycleError::SnapshotMalformed);
    }
    let side = match fields[3] {
        "B" => OrderSide::Buy,
        "S" => OrderSide::Sell,
        _ => return Err(LifecycleError::SnapshotMalformed),
    };
    let post_only = parse_bool(fields[6])?;
    let reduce_only = parse_bool(fields[7])?;
    let state = match fields[9] {
        "pending_submit" => LifecycleState::PendingSubmit,
        "submitted" => LifecycleState::Submitted,
        "accepted" => LifecycleState::Accepted,
        "partially_filled" => LifecycleState::PartiallyFilled,
        "pending_cancel" => LifecycleState::PendingCancel,
        "canceled" => LifecycleState::Canceled,
        "filled" => LifecycleState::Filled,
        "rejected" => LifecycleState::Rejected,
        _ => return Err(LifecycleError::SnapshotMalformed),
    };
    let price: f64 = fields[4]
        .parse()
        .map_err(|_| LifecycleError::SnapshotMalformed)?;
    let quantity: f64 = fields[5]
        .parse()
        .map_err(|_| LifecycleError::SnapshotMalformed)?;
    let source_sequence: u64 = fields[8]
        .parse()
        .map_err(|_| LifecycleError::SnapshotMalformed)?;
    let filled_quantity: f64 = fields[10]
        .parse()
        .map_err(|_| LifecycleError::SnapshotMalformed)?;
    if fields[1].is_empty()
        || fields[2].is_empty()
        || !price.is_finite()
        || !quantity.is_finite()
        || !filled_quantity.is_finite()
        || price <= 0.0
        || quantity <= 0.0
        || filled_quantity < 0.0
        || filled_quantity > quantity + 1e-12
    {
        return Err(LifecycleError::SnapshotMalformed);
    }
    Ok(ManagedOrderSnapshot {
        client_order_id: fields[1].to_owned(),
        plan: OrderPlan {
            instrument: fields[2].to_owned(),
            side,
            price,
            quantity,
            post_only,
            reduce_only,
            source_sequence,
        },
        state,
        filled_quantity,
    })
}

fn parse_bool(value: &str) -> Result<bool, LifecycleError> {
    match value {
        "0" => Ok(false),
        "1" => Ok(true),
        _ => Err(LifecycleError::SnapshotMalformed),
    }
}
