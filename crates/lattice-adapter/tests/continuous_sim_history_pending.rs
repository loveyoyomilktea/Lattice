use lattice_adapter::SimAttributionBridge;

#[test]
fn evicting_recent_raw_fills_does_not_evict_native_pending_markouts() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for i in 0..6_000_u64 {
        bridge
            .on_fill("BTC", 99.0, 1.0, "BUY", None, i, "MAKER_ENTRY")
            .unwrap();
    }
    let s = bridge.snapshot();
    assert_eq!(s.fill_updates, 6_000);
    assert_eq!(s.nt_fill_history.len(), 5_000);
    assert_eq!(s.nt_fill_history[0].ts_event, 1_000);
    assert_eq!(s.metrics_v2.markout_sample_counts, [0; 4]);
    bridge
        .resolve_markouts("BTC", 301_000_000_000, Some(100.0))
        .unwrap();
    assert_eq!(bridge.drain_matured_labels("BTC").unwrap().len(), 24_000);
    assert_eq!(
        bridge.snapshot_summary().metrics_v2.markout_sample_counts,
        [6_000; 4]
    );
    assert!(!bridge.snapshot_summary().fail_closed);
}
