//! Native behavioral tests; run only in the coordinated build activity.
use lattice_adapter::maker_inventory::*;
use lattice_adapter::maker_ladder::*;
use market_maker_rs::Decimal;
fn d(s: &str) -> Decimal {
    s.parse().unwrap()
}
fn run(q: &str, occupied: &str, baseline: &str) -> InventoryDecision {
    decide(
        &InventoryConfig {
            size_boost: d("1"),
            min_notional: d("5"),
        },
        &InventoryState {
            q: NetPositionBase(d(q)),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d(q)),
            raw_z_obi: d("0"),
            raw_z_ofi: d("0"),
            predicted_direction: d("0"),
            occupied_notional: d(occupied),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        },
        &vec![d(baseline); 3],
        &vec![d(baseline); 3],
    )
    .unwrap()
}
#[test]
fn neutral_signals_keep_both_baselines_fixed() {
    let neutral = run("0", "0", "20");
    assert_eq!(neutral.buy_budgets, vec![d("20"); 3]);
    assert_eq!(neutral.sell_budgets, neutral.buy_budgets);
    let long = run("0.5", "0", "20");
    assert_eq!(long.buy_budgets, vec![d("20"); 3]);
    assert_eq!(long.sell_budgets, vec![d("20"); 3]);
    let short = run("-0.5", "0", "20");
    assert_eq!(long.buy_budgets, short.sell_budgets);
    assert_eq!(long.sell_budgets, short.buy_budgets);
}
#[test]
fn baseline_floor_is_shared_without_strong_side_tilt() {
    let x = run("0.5", "850", "5");
    assert_eq!(x.buy_status, SideStatus::Active);
    assert_eq!(x.buy_budgets, vec![d("5"); 3]);
    assert_eq!(x.scale, d("1"));
    assert_eq!(x.sell_budgets, vec![d("5"); 3]);
}
#[test]
fn floor_is_shared_and_does_not_clip_to_remaining_capital() {
    let x = run("0.5", "980", "20");
    assert_eq!(x.intent, StrategyIntent::AllocationCritical);
    assert_eq!(x.buy_status, SideStatus::AllocationCritical);
    assert_eq!(x.sell_status, SideStatus::AllocationCritical);
    assert_eq!(x.buy_status, SideStatus::AllocationCritical);
    assert_eq!(x.sell_status, SideStatus::AllocationCritical);
    assert!(x.buy_budgets.is_empty() && x.sell_budgets.is_empty());
    // MMRS rejects the common-floor ladder instead of a Lattice capital clip.
}
#[test]
fn weak_side_only_uses_raw_significance_and_reducing_prediction() {
    let config = InventoryConfig::new(d("5"));
    assert_eq!(config.size_boost, d("1"));
    for (q_eff, direction, obi, ofi, bid, ask) in [
        ("5", "-1", "1.01", "0", "20", "30"),
        ("-5", "1", "0", "-1.01", "30", "20"),
        ("5", "-1", "1", "-1", "20", "20"),
        ("5", "1", "2", "0", "20", "20"),
        ("5", "0", "2", "0", "20", "20"),
        ("0", "-1", "2", "0", "20", "20"),
    ] {
        let state = InventoryState {
            q: NetPositionBase(d("0")),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d(q_eff)),
            raw_z_obi: d(obi),
            raw_z_ofi: d(ofi),
            predicted_direction: d(direction),
            occupied_notional: d("0"),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        };
        let x = decide(&config, &state, &[d("20")], &[d("20")]).unwrap();
        assert_eq!(x.buy_budgets, vec![d(bid)]);
        assert_eq!(x.sell_budgets, vec![d(ask)]);
        assert_eq!(x.normalized_inventory, d(q_eff) / d("10"));
    }
}
#[test]
fn raw_hard_boundary_ignores_effective_inventory_sign() {
    for (q, eff, disabled, intent) in [
        ("6.5", "-5", None, StrategyIntent::Normal),
        ("6.5001", "-5", Some(true), StrategyIntent::ReduceOnlyAsk),
        ("-6.5001", "5", Some(false), StrategyIntent::ReduceOnlyBid),
    ] {
        let state = InventoryState {
            q: NetPositionBase(d(q)),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d(eff)),
            raw_z_obi: d("0"),
            raw_z_ofi: d("0"),
            predicted_direction: d("0"),
            occupied_notional: d("0"),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        };
        let x = decide(
            &InventoryConfig::new(d("5")),
            &state,
            &[d("20")],
            &[d("20")],
        )
        .unwrap();
        assert_eq!(x.intent, intent);
        if let Some(buy) = disabled {
            assert_eq!(
                if buy { x.buy_status } else { x.sell_status },
                SideStatus::DisabledHardInventory
            );
            assert!(if buy {
                x.buy_budgets.is_empty()
            } else {
                x.sell_budgets.is_empty()
            });
            assert_eq!(
                if buy { x.sell_budgets } else { x.buy_budgets },
                vec![d("20")]
            );
        }
    }
}
#[test]
fn vpin_scale_rejects_values_outside_open_closed_unit_interval() {
    let expected_vpin_scale = ["0.5", "1", "1.01"];
    for scale in expected_vpin_scale {
        let state = InventoryState {
            q: NetPositionBase(d("0")),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d("0")),
            raw_z_obi: d("0"),
            raw_z_ofi: d("0"),
            predicted_direction: d("0"),
            occupied_notional: d("0"),
            allocation: d("1000"),
            vpin_scale: d(scale),
            strong_pause: false,
            all_cancel: false,
        };
        let result = decide(
            &InventoryConfig::new(d("5")),
            &state,
            &[d("20")],
            &[d("20")],
        );
        assert_eq!(result.is_err(), scale == "1.01");
    }
}

#[test]
fn vpin_policy_scales_both_sides_and_pauses_raw_accumulating_side() {
    let config = InventoryConfig::new(d("5"));
    let mut state = InventoryState {
        q: NetPositionBase(d("2")),
        mid: MidPrice(d("100")),
        q_eff: NetPositionBase(d("2")),
        raw_z_obi: d("0"),
        raw_z_ofi: d("0"),
        predicted_direction: d("0"),
        occupied_notional: d("0"),
        allocation: d("1000"),
        vpin_scale: d("0.5"),
        strong_pause: true,
        all_cancel: false,
    };
    let x = decide(&config, &state, &[d("20")], &[d("20")]).unwrap();
    assert!(x.buy_budgets.is_empty());
    assert_eq!(x.sell_budgets, vec![d("10")]);
    state.q = NetPositionBase(d("-2"));
    let x = decide(&config, &state, &[d("20")], &[d("20")]).unwrap();
    assert_eq!(x.buy_budgets, vec![d("10")]);
    assert!(x.sell_budgets.is_empty());
}

#[test]
fn vpin_zero_inventory_pauses_both_and_all_cancel_has_cancel_intent() {
    let config = InventoryConfig::new(d("5"));
    let mut state = InventoryState {
        q: NetPositionBase(d("0")),
        mid: MidPrice(d("100")),
        q_eff: NetPositionBase(d("0")),
        raw_z_obi: d("0"),
        raw_z_ofi: d("0"),
        predicted_direction: d("0"),
        occupied_notional: d("0"),
        allocation: d("1000"),
        vpin_scale: d("1"),
        strong_pause: true,
        all_cancel: false,
    };
    let x = decide(&config, &state, &[d("20")], &[d("20")]).unwrap();
    assert!(x.buy_budgets.is_empty() && x.sell_budgets.is_empty());
    state.strong_pause = false;
    state.all_cancel = true;
    let x = decide(&config, &state, &[d("20")], &[d("20")]).unwrap();
    assert_eq!(x.intent, StrategyIntent::CancelAll);
    assert!(x.buy_budgets.is_empty() && x.sell_budgets.is_empty());
}
#[test]
fn critical_allocation_only_emits_strategy_intent() {
    let x = run("0", "1000", "20");
    assert_eq!(x.intent, StrategyIntent::AllocationCritical);
    assert!(x.buy_budgets.is_empty() && x.sell_budgets.is_empty());
}
#[test]
fn explicit_budgets_preserve_unequal_inventory_floor_and_provenance() {
    let baseline = vec![d("10"), d("90")];
    let decision = decide(
        &InventoryConfig {
            size_boost: d("1"),
            min_notional: d("5"),
        },
        &InventoryState {
            q: NetPositionBase(d("0")),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d("0")),
            raw_z_obi: d("0"),
            raw_z_ofi: d("0"),
            predicted_direction: d("0"),
            occupied_notional: d("900"),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        },
        &baseline,
        &baseline,
    )
    .unwrap();
    assert_eq!(decision.scale, d("0.5"));
    assert_eq!(decision.buy_budgets, vec![d("5"), d("45")]);
    let mut c = config("50", "100");
    c.levels = vec![
        PricedLevel {
            price: d("100"),
            weight: d("1"),
        },
        PricedLevel {
            price: d("100"),
            weight: d("9"),
        },
    ];
    let levels = build_ladder_with_budgets(&c, &decision.buy_budgets).unwrap();
    assert_eq!(
        levels.iter().map(|l| l.notional).collect::<Vec<_>>(),
        vec![d("5"), d("45")]
    );
    validate_baseline_weights(&baseline, &[d("1"), d("9")]).unwrap();
    validate_baseline_weights(&baseline, &[d("10"), d("90")]).unwrap();
    assert!(validate_baseline_weights(&baseline, &[d("1"), d("1")]).is_err());
    assert!(validate_baseline_weights(&[d("20"), d("20")], &[d("1"), d("3")]).is_err());
    let error = build_ladder_with_budgets(&c, &[d("4"), d("46")]).unwrap_err();
    match error {
        LadderError::BelowMinimum(facts) => {
            assert_eq!(facts.level, 0);
            assert_eq!(facts.allocated_budget, d("4"));
        }
        other => panic!("expected exact level floor failure, got {other:?}"),
    }
}

fn config(budget: &str, price: &str) -> LadderConfig {
    LadderConfig {
        symbol: "TEST".into(),
        side: Side::Bid,
        side_budget: d(budget),
        step_size: d("0.01"),
        min_quantity: d("0.01"),
        min_notional: d("5"),
        levels: vec![PricedLevel {
            price: d(price),
            weight: d("1"),
        }],
    }
}
#[test]
fn price_101_budget_5_is_a_rich_error() {
    let err = build_ladder(&config("5", "101")).unwrap_err();
    match err {
        LadderError::BelowMinimum(x) => {
            assert_eq!(x.symbol, "TEST");
            assert_eq!(x.level, 0);
            assert_eq!(x.quantity, d("0.04"));
            assert_eq!(x.notional, d("4.04"));
            assert_eq!(x.allocated_budget, d("5"));
            assert_eq!(x.price, d("101"));
        }
        other => panic!("expected rich floor error, got {other:?}"),
    }
}
#[test]
fn supplied_prices_and_unequal_weights_preserve_budget() {
    let mut c = config("30", "100");
    c.levels.push(PricedLevel {
        price: d("101"),
        weight: d("2"),
    });
    let levels = build_ladder(&c).unwrap();
    assert_eq!(levels[0].notional, d("10"));
    assert_eq!(levels[1].price, d("101"));
    assert!(levels[1].notional <= d("20"));
    assert!(levels.iter().map(|l| l.notional).sum::<Decimal>() <= c.side_budget);
}
#[test]
fn invalid_baseline_or_units_are_errors() {
    let c = InventoryConfig {
        size_boost: d("1"),
        min_notional: d("5"),
    };
    let mut s = InventoryState {
        q: NetPositionBase(d("0")),
        mid: MidPrice(d("100")),
        q_eff: NetPositionBase(d("0")),
        raw_z_obi: d("0"),
        raw_z_ofi: d("0"),
        predicted_direction: d("0"),
        occupied_notional: d("0"),
        allocation: d("1000"),
        vpin_scale: d("1"),
        strong_pause: false,
        all_cancel: false,
    };
    assert!(decide(&c, &s, &[d("4")], &[d("5")]).is_err());
    s.mid = MidPrice(d("0"));
    assert!(decide(&c, &s, &[d("5")], &[d("5")]).is_err());
    let mut c = config("30", "100");
    c.levels[0].weight = d("0");
    assert!(build_ladder(&c).is_err());
}
