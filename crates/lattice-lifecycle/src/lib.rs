pub mod flatten;
pub mod persistence;
pub mod reconciliation;
pub mod remote;
pub mod restart;
pub mod universe_coordinator;

use lattice_core::OrderPlan;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LifecycleState {
    PendingSubmit,
    Submitted,
    Accepted,
    PartiallyFilled,
    PendingCancel,
    Canceled,
    Filled,
    Rejected,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum LifecycleEvent {
    Submitted,
    Accepted,
    PartiallyFilled { quantity: f64 },
    Filled { quantity: f64 },
    CancelRequested,
    Canceled,
    Rejected,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LifecycleError {
    InvalidOrderFlags,
    InvalidQuantity,
    InvalidTransition,
    OwnershipMismatch,
    SnapshotMalformed,
    TerminalState,
    Overfill,
}

#[derive(Debug, Clone, PartialEq)]
pub struct ManagedOrder {
    client_order_id: String,
    plan: OrderPlan,
    state: LifecycleState,
    filled_quantity: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct ManagedOrderSnapshot {
    pub client_order_id: String,
    pub plan: OrderPlan,
    pub state: LifecycleState,
    pub filled_quantity: f64,
}

impl ManagedOrder {
    pub fn new(client_order_id: &str, plan: OrderPlan) -> Result<Self, LifecycleError> {
        if client_order_id.is_empty() || !plan.quantity.is_finite() || plan.quantity <= 0.0 {
            return Err(LifecycleError::InvalidQuantity);
        }
        if plan.reduce_only == plan.post_only {
            return Err(LifecycleError::InvalidOrderFlags);
        }
        Ok(Self {
            client_order_id: client_order_id.to_owned(),
            plan,
            state: LifecycleState::PendingSubmit,
            filled_quantity: 0.0,
        })
    }

    pub fn state(&self) -> LifecycleState {
        self.state
    }
    pub fn remaining_quantity(&self) -> f64 {
        self.plan.quantity - self.filled_quantity
    }
    pub fn is_emergency(&self) -> bool {
        self.plan.reduce_only && !self.plan.post_only
    }

    pub fn snapshot(&self) -> ManagedOrderSnapshot {
        ManagedOrderSnapshot {
            client_order_id: self.client_order_id.clone(),
            plan: self.plan.clone(),
            state: self.state,
            filled_quantity: self.filled_quantity,
        }
    }

    pub fn restore(snapshot: ManagedOrderSnapshot) -> Result<Self, LifecycleError> {
        let order = Self::new(&snapshot.client_order_id, snapshot.plan)?;
        if !snapshot.filled_quantity.is_finite()
            || snapshot.filled_quantity < 0.0
            || snapshot.filled_quantity > order.plan.quantity + 1e-12
        {
            return Err(LifecycleError::InvalidQuantity);
        }
        if matches!(snapshot.state, LifecycleState::PendingSubmit) && snapshot.filled_quantity > 0.0
        {
            return Err(LifecycleError::InvalidTransition);
        }
        Ok(Self {
            client_order_id: snapshot.client_order_id,
            plan: order.plan,
            state: snapshot.state,
            filled_quantity: snapshot.filled_quantity,
        })
    }

    pub fn apply(&mut self, event: LifecycleEvent) -> Result<(), LifecycleError> {
        if matches!(
            self.state,
            LifecycleState::Canceled | LifecycleState::Filled | LifecycleState::Rejected
        ) {
            return Err(LifecycleError::TerminalState);
        }
        match (self.state, event) {
            (LifecycleState::PendingSubmit, LifecycleEvent::Submitted) => {
                self.state = LifecycleState::Submitted
            }
            (LifecycleState::Submitted, LifecycleEvent::Accepted) => {
                self.state = LifecycleState::Accepted
            }
            (
                LifecycleState::Accepted | LifecycleState::PartiallyFilled,
                LifecycleEvent::PartiallyFilled { quantity },
            ) => {
                self.record_fill(quantity)?;
                self.state = LifecycleState::PartiallyFilled;
            }
            (
                LifecycleState::Accepted | LifecycleState::PartiallyFilled,
                LifecycleEvent::Filled { quantity },
            ) => {
                self.record_fill(quantity)?;
                if self.remaining_quantity().abs() > 1e-12 {
                    return Err(LifecycleError::InvalidQuantity);
                }
                self.state = LifecycleState::Filled;
            }
            (
                LifecycleState::Accepted | LifecycleState::PartiallyFilled,
                LifecycleEvent::CancelRequested,
            ) => self.state = LifecycleState::PendingCancel,
            (LifecycleState::PendingCancel, LifecycleEvent::Canceled) => {
                self.state = LifecycleState::Canceled
            }
            (_, LifecycleEvent::Rejected) => self.state = LifecycleState::Rejected,
            _ => return Err(LifecycleError::InvalidTransition),
        }
        Ok(())
    }

    fn record_fill(&mut self, quantity: f64) -> Result<(), LifecycleError> {
        if !quantity.is_finite() || quantity <= 0.0 {
            return Err(LifecycleError::InvalidQuantity);
        }
        let next = self.filled_quantity + quantity;
        if next > self.plan.quantity + 1e-12 {
            return Err(LifecycleError::Overfill);
        }
        self.filled_quantity = next;
        Ok(())
    }
}

pub fn restore_owned_order_snapshots(
    owner_token: &str,
    snapshots: Vec<ManagedOrderSnapshot>,
) -> Result<Vec<ManagedOrder>, LifecycleError> {
    if owner_token.is_empty() {
        return Err(LifecycleError::OwnershipMismatch);
    }
    let mut ids = std::collections::HashSet::new();
    let mut restored = Vec::with_capacity(snapshots.len());
    for snapshot in snapshots {
        if !snapshot.client_order_id.starts_with(owner_token)
            || !ids.insert(snapshot.client_order_id.clone())
        {
            return Err(LifecycleError::OwnershipMismatch);
        }
        restored.push(ManagedOrder::restore(snapshot)?);
    }
    Ok(restored)
}
