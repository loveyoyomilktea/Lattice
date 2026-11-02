use lattice_adapter::SimAttributionBridge;

#[test]
fn oversized_native_fact_and_instrument_capacity_fail_closed() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    let large = "x".repeat(4097);
    assert!(bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", Some(&large), 0, "MAKER_ENTRY")
        .is_err());
    assert!(bridge.snapshot().fail_closed);
    assert_eq!(bridge.snapshot().history_capacity_rejections, 1);
    assert_eq!(bridge.snapshot().fill_updates, 0);
    let mut economics = SimAttributionBridge::new();
    assert!(economics.on_position_closed(Some(&large)).is_err());
    assert!(economics.snapshot().fail_closed);
    assert!(economics.snapshot().nt_realized_pnl_events.is_empty());
    assert!(bridge.snapshot().nt_commission_events.is_empty());
    let mut bridge = SimAttributionBridge::new();
    for i in 0..256 {
        bridge.on_quote(&format!("I{i}"), 99.0, 101.0, 0).unwrap();
    }
    assert!(bridge.on_quote("overflow", 99.0, 101.0, 0).is_err());
    assert!(bridge.snapshot().fail_closed);
    assert_eq!(bridge.snapshot().quote_updates, 256);
    bridge.on_quote("I0", 109.0, 111.0, 1_000_000_000).unwrap();
}

#[test]
fn metrics_v2_exposes_independent_horizons_missing_quotes_and_owner_scope() {
    let mut bridge = SimAttributionBridge::new();
    assert_eq!(bridge.snapshot().metrics_v2.markout_values, [None; 4]);
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", None, 0, "MAKER_ENTRY")
        .unwrap();
    bridge.resolve_markouts("BTC", 1_000_000_000, None).unwrap();
    let btc = bridge.on_quote("BTC", 109.0, 111.0, 5_000_000_000).unwrap();
    assert_eq!(
        btc.metrics_v2.markout_values,
        [None, Some(-10.0), None, None]
    );
    assert_eq!(btc.metrics_v2.markout_sample_counts, [0, 1, 0, 0]);
    assert_eq!(btc.metrics_v2.markout_unavailable_counts, [1, 0, 0, 0]);
    assert_eq!(btc.metrics_v2.markout_capacity_rejections, 0);
    let eth = bridge
        .on_quote("ETH", 999.0, 1001.0, 5_000_000_000)
        .unwrap();
    assert_eq!(eth.metrics_v2.markout_sample_counts, [0; 4]);
    assert_eq!(eth.metrics.markout_5s, 0.0);
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_sample_counts,
        [0, 1, 0, 0]
    );
    assert!(!bridge.snapshot().fail_closed);
    assert_eq!(bridge.snapshot().history_capacity_rejections, 0);
}

#[test]
fn cross_instrument_quote_cannot_resolve_another_fill() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", Some("0.1 USDT"), 0, "MAKER_ENTRY")
        .unwrap();
    bridge
        .on_quote("ETH", 999.0, 1001.0, 1_000_000_000)
        .unwrap();
    assert_eq!(bridge.snapshot().metrics.markout_1s, 0.0);
    let btc = bridge.on_quote("BTC", 109.0, 111.0, 1_000_000_000).unwrap();
    assert_eq!(btc.metrics.markout_1s, -10.0);
}

#[test]
fn fill_history_rolls_without_losing_lifetime_or_pending_labels() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for _ in 0..10_000 {
        bridge
            .on_fill("BTC", 99.0, 1.0, "BUY", Some("0.1 USDT"), 0, "MAKER_ENTRY")
            .unwrap();
    }
    bridge
        .on_quote("BTC", 109.0, 111.0, 301_000_000_000)
        .unwrap();
    bridge.drain_matured_labels("BTC").unwrap();
    bridge
        .on_fill(
            "BTC",
            99.0,
            1.0,
            "BUY",
            Some("0.1 USDT"),
            301_000_000_001,
            "MAKER_ENTRY",
        )
        .unwrap();
    assert_eq!(bridge.snapshot().fill_updates, 10_001);
    assert_eq!(bridge.snapshot().nt_commission_events.len(), 5_000);
    assert_eq!(bridge.snapshot().nt_commission_event_count, 10_001);
    assert!(!bridge.snapshot().fail_closed);
    assert_eq!(bridge.snapshot().history_capacity_rejections, 0);
    bridge.on_position_closed(Some("-1.23 USDT")).unwrap();
    assert_eq!(bridge.snapshot().nt_realized_pnl_events.len(), 1);
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_sample_counts,
        [10_000; 4]
    );
    assert_eq!(
        bridge
            .snapshot()
            .nt_derived_maker_entry_execution_deviation_samples,
        10_001
    );
}

#[test]
fn economics_history_rolls_and_preserves_native_strings() {
    let mut bridge = SimAttributionBridge::new();
    for _ in 0..10_000 {
        bridge.on_position_closed(Some("-1.23 USDT")).unwrap();
    }
    bridge.on_position_closed(Some("-1.23 USDT")).unwrap();
    assert_eq!(bridge.snapshot().nt_realized_pnl_events.len(), 5_000);
    assert_eq!(bridge.snapshot().nt_realized_pnl_event_count, 10_001);
    assert!(!bridge.snapshot().fail_closed);
    assert_eq!(
        bridge.snapshot().nt_realized_pnl.as_deref(),
        Some("-1.23 USDT")
    );
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", None, 0, "MAKER_ENTRY")
        .unwrap();
}

#[test]
fn market_label_matures_only_after_horizon_and_retains_decision_feature_identity() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    let pending = bridge
        .observe_market_signal("BTC", "decision-7", 41, 0, &[0.25, -0.5], 1_000_000_000)
        .unwrap();
    assert_eq!(pending, ());
    bridge
        .resolve_markouts("BTC", 999_999_999, Some(111.0))
        .unwrap();
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
    bridge
        .resolve_markouts("BTC", 1_000_000_000, Some(110.0))
        .unwrap();
    let matured = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(matured.len(), 1);
    assert_eq!(matured[0].decision_id, "decision-7");
    assert_eq!(matured[0].feature_epoch, 41);
    assert!((matured[0].label.unwrap() - (110.0_f64 / 100.0).ln()).abs() < 1e-14);
    assert_eq!(matured[0].label_role, "MARKET");
    assert!(!matured[0].execution_calibrated);
}

#[test]
fn market_features_are_not_fill_labels_and_fill_keeps_its_role_identity() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .observe_market_signal("BTC", "decision-8", 42, 0, &[1.0], 1_000_000_000)
        .unwrap();
    bridge
        .on_fill("BTC", 99.0, 1.0, "BUY", None, 10, "MAKER_ENTRY")
        .unwrap();
    bridge
        .resolve_markouts("BTC", 1_000_000_010, Some(101.0))
        .unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    let labels: Vec<_> = labels
        .into_iter()
        .filter(|x| x.label_role == "MARKET")
        .collect();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].label_role, "MARKET");
    assert_eq!(labels[0].decision_id, "decision-8");
    assert_eq!(labels[0].feature_epoch, 42);
    assert_eq!(bridge.snapshot().fill_updates, 1);
    assert_eq!(
        bridge.snapshot().metrics_v2.markout_sample_counts,
        [1, 0, 0, 0]
    );
}

#[test]
fn market_label_without_fill_is_available_but_never_execution_calibrated() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .observe_market_signal("BTC", "decision-9", 43, 0, &[0.0], 1_000_000_000)
        .unwrap();
    bridge
        .resolve_markouts("BTC", 1_000_000_000, Some(99.0))
        .unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].label_role, "MARKET");
    assert!(!labels[0].execution_calibrated);
    assert_eq!(bridge.snapshot().fill_updates, 0);
    assert_eq!(bridge.snapshot().metrics_v2.markout_sample_counts, [0; 4]);
}

#[test]
fn quote_and_timer_share_maturity_and_missing_is_final() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    bridge
        .observe_market_signal("BTC", "timer", 7, 0, &[0.5], 25)
        .unwrap();
    bridge.resolve_markouts("BTC", 24, None).unwrap();
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
    bridge.resolve_markouts("BTC", 25, None).unwrap();
    bridge.on_quote("BTC", 109.0, 111.0, 26).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].label, None);
    assert_eq!(labels[0].horizon_ns, 25);
    assert_eq!(labels[0].matured_ts, 25);
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
    bridge
        .observe_market_signal("BTC", "quote", 8, 26, &[-0.5], 10)
        .unwrap();
    bridge.on_quote("BTC", 119.0, 121.0, 36).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 1);
    assert_eq!(labels[0].decision_id, "quote");
    assert!((labels[0].label.unwrap() - (120.0_f64 / 110.0).ln()).abs() < 1e-14);
}

#[test]
fn fill_labels_preserve_nt_role_and_explicit_decision_link_without_lookup_ledger() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for (role, side) in [
        ("MAKER_ENTRY", "BUY"),
        ("MAKER_CLOSE", "SELL"),
        ("FLATTEN", "BUY"),
    ] {
        bridge
            .on_fill_with_signal(
                "BTC",
                99.0,
                1.0,
                side,
                None,
                0,
                role,
                "native-order",
                "decision",
                9,
                &[0.25],
            )
            .unwrap();
    }
    bridge.on_quote("BTC", 109.0, 111.0, 1_000_000_000).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 3);
    for (label, role) in labels.iter().zip(["MAKER_ENTRY", "MAKER_CLOSE", "FLATTEN"]) {
        assert_eq!(label.label_role, role);
        assert_eq!(label.client_order_id.as_deref(), Some("native-order"));
        assert_eq!(label.decision_id, "decision");
        assert_eq!(label.feature_epoch, 9);
        assert_eq!(label.features, vec![0.25]);
    }
    assert!(labels[0].label.unwrap() > 0.0);
    assert!(labels[1].label.unwrap() < 0.0);
    assert!(labels[2].label.unwrap() > 0.0);
}

#[test]
fn market_pending_and_undrained_output_are_bounded_without_silent_eviction() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for batch in 0..4 {
        for _ in 0..10_000 {
            bridge
                .observe_market_signal("BTC", "bounded", 1, batch * 2, &[0.0], 1)
                .unwrap();
        }
        bridge
            .resolve_markouts("BTC", batch * 2 + 1, Some(100.0))
            .unwrap();
    }
    assert!(bridge
        .observe_market_signal("BTC", "overflow", 1, 8, &[0.0], 1)
        .is_err());
    assert_eq!(bridge.drain_matured_labels("BTC").unwrap().len(), 40_000);
    assert!(bridge.drain_matured_labels("BTC").unwrap().is_empty());
}

#[test]
fn market_rejects_zero_or_overflow_horizon_and_future_quote_features() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 10).unwrap();
    assert!(bridge
        .observe_market_signal("BTC", "d", 1, 10, &[0.0], 0)
        .is_err());
    assert!(bridge
        .observe_market_signal("BTC", "d", 1, u64::MAX, &[0.0], 1)
        .is_err());
    assert!(bridge
        .observe_market_signal("BTC", "d", 1, 9, &[0.0], 1)
        .is_err());
}

#[test]
fn pending_capacity_rejection_preserves_accepted_labels() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for _ in 0..10_000 {
        bridge
            .observe_market_signal("BTC", "d", 1, 0, &[0.0], 10)
            .unwrap();
    }
    assert!(bridge
        .observe_market_signal("BTC", "overflow", 1, 0, &[0.0], 10)
        .is_err());
    bridge.resolve_markouts("BTC", 10, Some(f64::NAN)).unwrap();
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 10_000);
    assert!(labels.iter().all(|label| label.label.is_none()));
    assert_eq!(bridge.snapshot().metrics_v2.markout_capacity_rejections, 1);
}

#[test]
fn fill_output_reserves_all_four_horizons_before_admission() {
    let mut bridge = SimAttributionBridge::new();
    bridge.on_quote("BTC", 99.0, 101.0, 0).unwrap();
    for _ in 0..10_000 {
        bridge
            .on_fill("BTC", 99.0, 1.0, "BUY", None, 0, "MAKER_CLOSE")
            .unwrap();
    }
    for ts in [
        1_000_000_000,
        5_000_000_000,
        30_000_000_000,
        300_000_000_000,
    ] {
        bridge.resolve_markouts("BTC", ts, Some(101.0)).unwrap();
    }
    let labels = bridge.drain_matured_labels("BTC").unwrap();
    assert_eq!(labels.len(), 40_000);
    assert!(labels.iter().all(|label| label.label_role == "MAKER_CLOSE"));
}
