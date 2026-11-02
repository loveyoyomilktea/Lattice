use lattice_adapter::SimAttributionBridge;

#[test]
fn continuous_history_rolls_after_ten_thousand_without_rejecting_native_facts() {
    let mut bridge = SimAttributionBridge::new();
    for i in 0..12_345_u64 {
        let ts = i * 301_000_000_000;
        bridge.on_quote("BTC", 99.0, 101.0, ts).unwrap();
        bridge.drain_matured_labels("BTC").unwrap();
        bridge
            .on_fill("BTC", 99.0, 2.0, "BUY", Some("0.1 USDT"), ts, "MAKER_ENTRY")
            .unwrap();
        bridge
            .on_position_closed(Some(&format!("{i} USDT")))
            .unwrap();
    }
    let snapshot = bridge.snapshot();
    assert!(!snapshot.fail_closed);
    assert_eq!(snapshot.fill_updates, 12_345);
    assert_eq!(snapshot.history_capacity_rejections, 0);
    assert_eq!(snapshot.nt_commission_events.len(), 5_000);
    assert_eq!(snapshot.nt_realized_pnl_events.len(), 5_000);
    assert_eq!(snapshot.nt_realized_pnl_events[0], "7345 USDT");
    assert_eq!(snapshot.nt_realized_pnl.as_deref(), Some("12344 USDT"));
    assert_eq!(
        snapshot.nt_derived_maker_entry_execution_deviation_samples,
        12_345
    );
    assert_eq!(
        snapshot.nt_derived_maker_entry_execution_deviation,
        Some(-1.0)
    );
    // Old raw records may roll off, but native SIM still owns pending resolution.
    assert_eq!(snapshot.metrics_v2.markout_sample_counts, [10_000; 4]);
    bridge
        .resolve_markouts("BTC", 12_345 * 301_000_000_000, Some(100.0))
        .unwrap();
    assert_eq!(bridge.drain_matured_labels("BTC").unwrap().len(), 4);
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_sample_counts,
        [10_000; 4]
    );
}
