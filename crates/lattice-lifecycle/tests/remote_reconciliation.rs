use lattice_lifecycle::remote::{
    reconcile, reconcile_with_mode, PositionMode, ReconciliationError, ReconciliationResult,
    RemoteOrder, RemotePosition,
};

#[test]
fn adopts_only_owned_orders_and_accepts_flat_remote_state() {
    let result = reconcile(
        "LATTICE-A",
        &[
            RemoteOrder {
                client_order_id: "LATTICE-A-BID-1".into(),
                status: "NEW".into(),
            },
            RemoteOrder {
                client_order_id: "OTHER-BID-1".into(),
                status: "NEW".into(),
            },
        ],
        &[RemotePosition {
            instrument: "BTCUSDT.BINANCE".into(),
            quantity: 0.0,
        }],
    )
    .unwrap();
    assert_eq!(
        result,
        ReconciliationResult {
            owned_open_orders: 1,
            foreign_orders: 1,
            nonzero_positions: 0,
            ready: false
        }
    );
}

#[test]
fn nonzero_remote_position_keeps_reconciliation_closed() {
    let result = reconcile(
        "LATTICE-A",
        &[],
        &[RemotePosition {
            instrument: "BTCUSDT.BINANCE".into(),
            quantity: 0.002,
        }],
    )
    .unwrap();
    assert!(!result.ready);
    assert_eq!(result.nonzero_positions, 1);
}

#[test]
fn invalid_remote_state_fails_closed() {
    let result = reconcile(
        "LATTICE-A",
        &[RemoteOrder {
            client_order_id: "LATTICE-A-BID-1".into(),
            status: "UNKNOWN".into(),
        }],
        &[],
    );
    assert_eq!(result, Err(ReconciliationError::InvalidOrderStatus));
}

#[test]
fn position_mode_mismatch_fails_closed_before_reconciliation() {
    let result = reconcile_with_mode(
        "LATTICE-A",
        PositionMode::Hedge,
        PositionMode::Netting,
        &[],
        &[],
    );
    assert_eq!(result, Err(ReconciliationError::PositionModeMismatch));
}
