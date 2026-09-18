#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum GateReason {
    NotReady,
    MarketDataNotReady,
    OrdersNotReconciled,
    PositionsNotReconciled,
    L2NotSynchronized,
    LifecycleParityFailed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ReconciliationStatus {
    Open,
    Closed(GateReason),
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct ReconciliationGate {
    pub market_data_ready: bool,
    pub owned_orders_reconciled: bool,
    pub positions_reconciled: bool,
    pub l2_synchronized: bool,
    pub lifecycle_parity: bool,
}

impl ReconciliationGate {
    pub fn status(&self) -> ReconciliationStatus {
        self.evaluate()
    }

    pub fn evaluate(&self) -> ReconciliationStatus {
        if !self.market_data_ready {
            return ReconciliationStatus::Closed(GateReason::MarketDataNotReady);
        }
        if !self.owned_orders_reconciled {
            return ReconciliationStatus::Closed(GateReason::OrdersNotReconciled);
        }
        if !self.positions_reconciled {
            return ReconciliationStatus::Closed(GateReason::PositionsNotReconciled);
        }
        if !self.l2_synchronized {
            return ReconciliationStatus::Closed(GateReason::L2NotSynchronized);
        }
        if !self.lifecycle_parity {
            return ReconciliationStatus::Closed(GateReason::LifecycleParityFailed);
        }
        ReconciliationStatus::Open
    }
}
