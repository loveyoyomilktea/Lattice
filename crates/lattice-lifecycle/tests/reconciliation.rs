use lattice_lifecycle::reconciliation::{GateReason, ReconciliationGate, ReconciliationStatus};

#[test]
fn gate_starts_closed_and_opens_only_after_all_requirements() {
    let mut gate = ReconciliationGate::default();
    assert_eq!(
        gate.status(),
        ReconciliationStatus::Closed(GateReason::MarketDataNotReady)
    );

    gate.market_data_ready = true;
    gate.owned_orders_reconciled = true;
    gate.positions_reconciled = true;
    gate.l2_synchronized = true;
    gate.lifecycle_parity = true;
    assert_eq!(gate.evaluate(), ReconciliationStatus::Open);
}

#[test]
fn any_disconnect_or_sequence_failure_closes_gate() {
    let mut gate = ReconciliationGate {
        market_data_ready: true,
        owned_orders_reconciled: true,
        positions_reconciled: true,
        l2_synchronized: true,
        lifecycle_parity: true,
    };
    assert_eq!(gate.evaluate(), ReconciliationStatus::Open);

    gate.market_data_ready = false;
    assert_eq!(
        gate.evaluate(),
        ReconciliationStatus::Closed(GateReason::MarketDataNotReady)
    );
}

#[test]
fn gate_reopens_only_after_reconciliation_is_restored() {
    let mut gate = ReconciliationGate {
        market_data_ready: true,
        owned_orders_reconciled: true,
        positions_reconciled: true,
        l2_synchronized: true,
        lifecycle_parity: true,
    };
    assert_eq!(gate.evaluate(), ReconciliationStatus::Open);

    gate.l2_synchronized = false;
    assert_eq!(
        gate.evaluate(),
        ReconciliationStatus::Closed(GateReason::L2NotSynchronized)
    );

    gate.l2_synchronized = true;
    assert_eq!(gate.evaluate(), ReconciliationStatus::Open);
}
