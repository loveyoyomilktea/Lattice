use lattice_adapter::SimAttributionBridge;

#[test]
fn gap_before_deadline_is_final_even_when_recovery_quote_arrives_first() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 10).unwrap();
    bridge
        .observe_market_signal("BTC", "old", 7, 10, &[1.0], 100)
        .unwrap();
    bridge.invalidate_market("BTC", 50).unwrap();
    assert!(bridge
        .observe_market_signal("BTC", "stale", 7, 51, &[1.0], 100)
        .is_err());
    bridge.on_quote("BTC", 109.0, 111.0, 110).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].label, None);
    assert_eq!(labels[0].feature_epoch, 7);
    bridge
        .observe_market_signal("BTC", "new", 8, 110, &[1.0], 10)
        .unwrap();
    bridge.on_quote("BTC", 119.0, 121.0, 120).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert!(labels[0].label.is_some());
}

#[test]
fn reset_invalidates_fill_horizons_without_rewriting_already_matured_evidence() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", None, 0, "MAKER_ENTRY")
        .unwrap();
    bridge.on_quote("BTC", 100.0, 102.0, 1_000_000_000).unwrap();
    bridge.invalidate_market("BTC", 2_000_000_000).unwrap();
    bridge
        .on_quote("BTC", 109.0, 111.0, 300_000_000_000)
        .unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 4);
    assert!(labels[0].label.is_some());
    assert!(labels[1..].iter().all(|label| label.label.is_none()));
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_sample_counts,
        [1, 0, 0, 0]
    );
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_unavailable_counts,
        [0, 1, 1, 1]
    );
}

#[test]
fn duplicate_and_out_of_order_quotes_are_rejected_before_resolution() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 10).unwrap();
    // An observation may arrive late, but a duplicate quote is not new evidence.
    bridge
        .observe_market_signal("BTC", "late", 1, 10, &[1.0], 10)
        .unwrap();
    bridge.resolve_markouts("BTC", 19, None).unwrap();
    assert_eq!(
        bridge.on_quote("BTC", 109.0, 111.0, 10).unwrap().status,
        "accepted"
    );
    assert_eq!(
        bridge.on_quote("BTC", 109.0, 111.0, 9).unwrap().status,
        "rejected_out_of_order"
    );
    assert_eq!(bridge.snapshot().quote_updates, 2);
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
    bridge.on_quote("BTC", 109.0, 111.0, 20).unwrap();
    assert_eq!(bridge.drain_matured_labels("BTC").unwrap().len(), 1);
}

#[test]
fn invalidation_watermark_blocks_replayed_quote_and_timer_cannot_restore_gap() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 10).unwrap();
    bridge
        .observe_market_signal("BTC", "gap", 2, 10, &[1.0], 10)
        .unwrap();
    bridge.invalidate_market("BTC", 20).unwrap();
    assert_eq!(
        bridge.on_quote("BTC", 109.0, 111.0, 20).unwrap().status,
        "rejected_out_of_order"
    );
    assert!(bridge.invalidate_market("BTC", 19).is_err());
    bridge.resolve_markouts("BTC", 21, Some(110.0)).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].label, None);
    assert_eq!(labels[0].matured_ts, 20);
    bridge.on_quote("BTC", 109.0, 111.0, 22).unwrap();
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
}
