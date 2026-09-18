use lattice_core::{OrderPlan, OrderSide};
use lattice_lifecycle::persistence::{
    read_snapshot, restore_and_reconcile, restore_and_reconcile_with_mode,
    restore_owned_snapshot_file, temporary_snapshot_path, write_snapshot_atomic,
};
use lattice_lifecycle::remote::{PositionMode, RemoteOrder, RemotePosition};
use lattice_lifecycle::restart::{decode_snapshot, encode_snapshot};
use lattice_lifecycle::{
    restore_owned_order_snapshots, LifecycleError, LifecycleEvent, LifecycleState, ManagedOrder,
};

fn normal_order() -> OrderPlan {
    OrderPlan {
        instrument: "BTCUSDT-PERP.BINANCE".into(),
        side: OrderSide::Buy,
        price: 100.0,
        quantity: 0.002,
        post_only: true,
        reduce_only: false,
        source_sequence: 42,
    }
}

#[test]
fn normal_order_transitions_submit_accept_partial_cancel() {
    let mut order = ManagedOrder::new("LATTICE-BID-1", normal_order()).unwrap();
    assert_eq!(order.state(), LifecycleState::PendingSubmit);
    order.apply(LifecycleEvent::Submitted).unwrap();
    order.apply(LifecycleEvent::Accepted).unwrap();
    order
        .apply(LifecycleEvent::PartiallyFilled { quantity: 0.001 })
        .unwrap();
    assert_eq!(order.remaining_quantity(), 0.001);
    order.apply(LifecycleEvent::CancelRequested).unwrap();
    order.apply(LifecycleEvent::Canceled).unwrap();
    assert_eq!(order.state(), LifecycleState::Canceled);
}

#[test]
fn rejects_overfill_and_preserves_terminal_state() {
    let mut order = ManagedOrder::new("LATTICE-BID-2", normal_order()).unwrap();
    order.apply(LifecycleEvent::Submitted).unwrap();
    order.apply(LifecycleEvent::Accepted).unwrap();
    order
        .apply(LifecycleEvent::Filled { quantity: 0.002 })
        .unwrap();
    assert_eq!(order.state(), LifecycleState::Filled);
    assert_eq!(
        order.apply(LifecycleEvent::Filled { quantity: 0.001 }),
        Err(LifecycleError::TerminalState)
    );
}

#[test]
fn emergency_order_must_be_reduce_only_and_not_post_only() {
    let mut plan = normal_order();
    plan.side = OrderSide::Sell;
    plan.post_only = false;
    plan.reduce_only = true;
    let order = ManagedOrder::new("RISK-FLAT-1", plan).unwrap();
    assert!(order.is_emergency());
}

#[test]
fn managed_order_snapshot_round_trips_partial_state() {
    let mut order = ManagedOrder::new("LATTICE-BTC-BID-1", normal_order()).unwrap();
    order.apply(LifecycleEvent::Submitted).unwrap();
    order.apply(LifecycleEvent::Accepted).unwrap();
    order
        .apply(LifecycleEvent::PartiallyFilled { quantity: 0.001 })
        .unwrap();
    let restored = ManagedOrder::restore(order.snapshot()).unwrap();
    assert_eq!(restored.state(), LifecycleState::PartiallyFilled);
    assert_eq!(restored.remaining_quantity(), 0.001);
}

#[test]
fn managed_order_restore_rejects_malformed_filled_quantity() {
    let mut snapshot = ManagedOrder::new("LATTICE-ETH-ASK-1", normal_order())
        .unwrap()
        .snapshot();
    snapshot.filled_quantity = 0.003;
    assert_eq!(
        ManagedOrder::restore(snapshot),
        Err(LifecycleError::InvalidQuantity)
    );
}

#[test]
fn restores_multisymbol_owned_namespace_atomically() {
    let btc = ManagedOrder::new("M-A-BTC-BID-1", normal_order())
        .unwrap()
        .snapshot();
    let mut eth_plan = normal_order();
    eth_plan.instrument = "ETHUSDT-PERP.BINANCE".into();
    let eth = ManagedOrder::new("M-A-ETH-ASK-1", eth_plan)
        .unwrap()
        .snapshot();
    let restored = restore_owned_order_snapshots("M-A-", vec![btc, eth]).unwrap();
    assert_eq!(restored.len(), 2);
}

#[test]
fn rejects_foreign_or_duplicate_snapshot_batch_without_partial_restore() {
    let owned = ManagedOrder::new("M-A-BTC-BID-1", normal_order())
        .unwrap()
        .snapshot();
    let foreign = ManagedOrder::new("M-B-ETH-ASK-1", normal_order())
        .unwrap()
        .snapshot();
    assert_eq!(
        restore_owned_order_snapshots("M-A-", vec![owned.clone(), foreign]),
        Err(LifecycleError::OwnershipMismatch)
    );
    assert_eq!(
        restore_owned_order_snapshots("M-A-", vec![owned.clone(), owned]),
        Err(LifecycleError::OwnershipMismatch)
    );
}

#[test]
fn snapshot_codec_round_trips_multisymbol_partial_orders() {
    let mut order = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();
    order.apply(LifecycleEvent::Submitted).unwrap();
    order.apply(LifecycleEvent::Accepted).unwrap();
    order
        .apply(LifecycleEvent::PartiallyFilled { quantity: 0.001 })
        .unwrap();
    let encoded = encode_snapshot(&order.snapshot()).unwrap();
    let decoded = decode_snapshot(&encoded).unwrap();
    assert_eq!(decoded.client_order_id, "M-A-BTC-BID-1");
    assert_eq!(decoded.filled_quantity, 0.001);
}

#[test]
fn snapshot_codec_rejects_version_and_nonfinite_data() {
    assert_eq!(
        decode_snapshot("BAD|x"),
        Err(LifecycleError::SnapshotMalformed)
    );
    assert_eq!(
        decode_snapshot(
            "LATTICE1|M-A-BTC-BID-1|BTCUSDT-PERP.BINANCE|B|NaN|0.002|1|0|1|accepted|0.001"
        ),
        Err(LifecycleError::SnapshotMalformed)
    );
}

#[test]
fn atomic_snapshot_write_round_trips_and_leaves_no_temporary_file() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 1));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let order = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();

    write_snapshot_atomic(&path, &order.snapshot()).unwrap();
    let restored = read_snapshot(&path).unwrap();

    assert_eq!(restored.client_order_id, "M-A-BTC-BID-1");
    assert_eq!(restored.plan.instrument, "BTCUSDT-PERP.BINANCE");
    assert!(!temporary_snapshot_path(&path).exists());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn atomic_snapshot_write_does_not_adopt_orphaned_temporary_file() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 2));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let temp = temporary_snapshot_path(&path);
    std::fs::write(&temp, "LATTICE1|foreign|bad|B|1|1|1|0|1|accepted|0").unwrap();

    assert!(read_snapshot(&path).is_err());
    assert!(temp.exists());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn restore_owned_snapshot_file_decodes_complete_batch_before_returning() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 3));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let btc = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();
    let mut eth_plan = normal_order();
    eth_plan.instrument = "ETHUSDT-PERP.BINANCE".into();
    let eth = ManagedOrder::new("M-A-ETH-ASK-1", eth_plan).unwrap();
    let payload = format!(
        "{}\n{}\n",
        encode_snapshot(&btc.snapshot()).unwrap(),
        encode_snapshot(&eth.snapshot()).unwrap()
    );
    std::fs::write(&path, payload).unwrap();

    let restored = restore_owned_snapshot_file("M-A-", &path).unwrap();
    assert_eq!(restored.len(), 2);

    std::fs::write(
        &path,
        format!("{}\nBAD|x\n", encode_snapshot(&btc.snapshot()).unwrap()),
    )
    .unwrap();
    assert!(restore_owned_snapshot_file("M-A-", &path).is_err());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn restore_and_reconcile_returns_closed_runtime_for_foreign_remote_state() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 4));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let order = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();
    std::fs::write(&path, encode_snapshot(&order.snapshot()).unwrap()).unwrap();

    let result = restore_and_reconcile(
        "M-A-",
        &path,
        &[RemoteOrder {
            client_order_id: "FOREIGN-BID-1".into(),
            status: "NEW".into(),
        }],
        &[RemotePosition {
            instrument: "BTCUSDT-PERP.BINANCE".into(),
            quantity: 0.0,
        }],
    )
    .unwrap();
    assert_eq!(result.orders.len(), 1);
    assert!(!result.reconciliation.ready);
    assert_eq!(result.reconciliation.foreign_orders, 1);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn restore_and_reconcile_opens_only_for_owned_orders_and_flat_positions() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 5));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let order = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();
    std::fs::write(&path, encode_snapshot(&order.snapshot()).unwrap()).unwrap();

    let result = restore_and_reconcile(
        "M-A-",
        &path,
        &[RemoteOrder {
            client_order_id: "M-A-BTC-BID-1".into(),
            status: "PARTIALLY_FILLED".into(),
        }],
        &[RemotePosition {
            instrument: "BTCUSDT-PERP.BINANCE".into(),
            quantity: 0.0,
        }],
    )
    .unwrap();
    assert_eq!(result.orders.len(), 1);
    assert!(result.reconciliation.ready);
    assert_eq!(result.reconciliation.owned_open_orders, 1);
    assert_eq!(result.reconciliation.foreign_orders, 0);
    assert_eq!(result.reconciliation.nonzero_positions, 0);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn mode_aware_restore_rejects_mismatch_before_runtime_admission() {
    let root =
        std::env::temp_dir().join(format!("lattice-persistence-{}-{}", std::process::id(), 6));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let path = root.join("orders.snapshot");
    let order = ManagedOrder::new("M-A-BTC-BID-1", normal_order()).unwrap();
    std::fs::write(&path, encode_snapshot(&order.snapshot()).unwrap()).unwrap();

    let result = restore_and_reconcile_with_mode(
        "M-A-",
        &path,
        PositionMode::Hedge,
        PositionMode::Netting,
        &[],
        &[],
    );
    assert!(result.is_err());
    let _ = std::fs::remove_dir_all(root);
}
