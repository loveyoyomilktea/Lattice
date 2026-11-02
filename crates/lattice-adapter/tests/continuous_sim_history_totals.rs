use lattice_adapter::SimAttributionBridge;

#[test]
fn lifetime_diagnostics_are_exact_and_raw_fills_are_the_recent_five_thousand() {
    let mut bridge = SimAttributionBridge::new();
    for i in 0..12_345_u64 {
        let ts = i * 301_000_000_000;
        bridge.on_quote("BTC", 99.0, 101.0, ts).unwrap();
        bridge.drain_matured_labels("BTC").unwrap();
        bridge
            .on_fill("BTC", 99.0, 2.0, "BUY", Some("0.1 USDT"), ts, "MAKER_ENTRY")
            .unwrap();
        bridge.on_position_closed(Some("-0.3 USDT")).unwrap();
    }
    let s = bridge.snapshot();
    assert_eq!(s.nt_fill_history.len(), 5_000);
    assert_eq!(s.nt_fill_history[0].ts_event, 7_345 * 301_000_000_000);
    assert_eq!(s.nt_fill_history[4_999].ts_event, 12_344 * 301_000_000_000);
    assert_eq!(s.nt_lifetime_commission_events, 12_345);
    assert_eq!(s.nt_commission_event_count, 12_345);
    assert_eq!(s.nt_commission_retained_count, 5_000);
    assert_eq!(s.nt_fill_retained_count, 5_000);
    assert_eq!(s.nt_realized_pnl_event_count, 12_345);
    assert_eq!(s.nt_realized_pnl_retained_count, 5_000);
    assert_eq!(s.nt_lifetime_realized_pnl_events, 12_345);
    assert_eq!(s.nt_lifetime_commission_totals, vec!["1234.5 USDT"]);
    assert_eq!(s.nt_lifetime_realized_pnl_totals, vec!["-3703.5 USDT"]);
    assert_eq!(s.nt_lifetime_commission_unaggregated, 0);
    assert_eq!(s.nt_lifetime_realized_pnl_unaggregated, 0);
    assert_eq!(
        s.nt_lifetime_fill_volume,
        vec![("BTC".into(), 24_690.0, 2_444_310.0)]
    );
    let summary = bridge.snapshot_summary();
    assert!(summary.nt_commission_events.is_empty());
    assert!(summary.nt_realized_pnl_events.is_empty());
    assert!(summary.nt_fill_history.is_empty());
    assert_eq!(summary.nt_commission_retained_count, 5_000);
    assert_eq!(summary.nt_fill_retained_count, 5_000);
    assert_eq!(summary.nt_realized_pnl_retained_count, 5_000);
    assert_eq!(summary.fill_updates, s.fill_updates);
    assert_eq!(
        summary.nt_lifetime_commission_totals,
        s.nt_lifetime_commission_totals
    );
}

#[test]
fn money_totals_preserve_units_and_report_unparseable_native_facts() {
    let mut bridge = SimAttributionBridge::new();
    for value in [
        "1.25 USDT",
        "-0.25 USDT",
        "2 BTC",
        "native-unparseable",
        "NaN USD",
        "12",
        "1,234.50 USD",
    ] {
        bridge.on_position_closed(Some(value)).unwrap();
    }
    let s = bridge.snapshot();
    assert_eq!(s.nt_lifetime_realized_pnl_events, 7);
    assert_eq!(
        s.nt_lifetime_realized_pnl_totals,
        vec!["2 BTC", "1234.5 USD", "1 USDT"]
    );
    assert_eq!(s.nt_lifetime_realized_pnl_unaggregated, 3);
    assert_eq!(s.nt_realized_pnl_events[3], "native-unparseable");
    assert!(!s.fail_closed);
}

#[test]
fn diagnostic_unit_budget_is_bounded_and_never_stops_raw_observations() {
    let mut bridge = SimAttributionBridge::new();
    for i in 0..300 {
        bridge
            .on_position_closed(Some(&format!("1 UNIT{i}")))
            .unwrap();
    }
    bridge.on_position_closed(Some("2 UNIT0")).unwrap();
    bridge.on_position_closed(Some("1,23 USD")).unwrap();
    let s = bridge.snapshot_summary();
    assert_eq!(s.nt_lifetime_realized_pnl_totals.len(), 256);
    assert_eq!(s.nt_lifetime_realized_pnl_unaggregated, 45);
    assert_eq!(s.nt_realized_pnl_event_count, 302);
    assert_eq!(s.nt_realized_pnl_retained_count, 302);
    assert_eq!(s.nt_lifetime_realized_pnl_totals[0], "3 UNIT0");
    assert!(!s.fail_closed);
}

#[test]
fn missing_commission_does_not_fabricate_event_and_volume_is_instrument_scoped() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge.on_quote("ETH", 9.0, 11.0, 0).unwrap();
    bridge
        .on_fill("BTC", 99.0, 2.0, "BUY", None, 0, "MAKER_CLOSE")
        .unwrap();
    bridge
        .on_fill("ETH", 11.0, 3.0, "SELL", Some("0.2 ETH"), 0, "FLATTEN")
        .unwrap();
    bridge.on_position_closed(None).unwrap();
    let s = bridge.snapshot_summary();
    assert_eq!(s.fill_updates, 2);
    assert_eq!(s.nt_fill_retained_count, 2);
    assert_eq!(s.nt_commission_event_count, 1);
    assert_eq!(s.nt_realized_pnl_event_count, 0);
    assert_eq!(s.nt_derived_maker_close_execution_deviation, Some(-1.0));
    assert_eq!(s.nt_derived_flatten_execution_deviation, Some(1.0));
    assert_eq!(
        s.nt_lifetime_fill_volume,
        vec![("BTC".into(), 2.0, 198.0), ("ETH".into(), 3.0, 33.0)]
    );
}
