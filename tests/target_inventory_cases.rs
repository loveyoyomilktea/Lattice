use maker_inventory::{InventoryConfig, InventoryState, QuantityBudget};
use market_maker_rs::Decimal;
use target_inventory::{
    IntentStatus, ObservedInventory, TargetIntent, TargetInventory, TransitionPermission,
};
fn observed() -> ObservedInventory {
    ObservedInventory {
        previous_target_sign: 0,
        remaining_long: d(0),
        remaining_short: d(0),
        opening_pending_long: d(0),
        opening_pending_short: d(0),
        close_pending_long: d(0),
        close_pending_short: d(0),
    }
}

#[test]
fn signed_base_contract_converts_checked_at_current_price() {
    let raw = intent("BTC", 1);
    let converted = raw
        .clone()
        .with_signed_base(d(2), d(-1), d(3), d(100))
        .unwrap();
    assert_eq!(converted.target_notional, d(200));
    assert_eq!(converted.lower_notional, d(-100));
    assert_eq!(converted.upper_notional, d(300));
    assert!(raw
        .clone()
        .with_signed_base(d(2), d(-1), d(3), d(0))
        .is_err());
    assert!(raw
        .with_signed_base(d(2), d(-1), Decimal::MAX, d(2))
        .is_err());
}

fn d(value: i64) -> Decimal {
    Decimal::from(value)
}
fn intent(symbol: &str, epoch: u64) -> TargetIntent {
    TargetIntent {
        symbol: symbol.into(),
        epoch,
        observed_at_ns: 10,
        valid_until_ns: 20,
        target_notional: d(10),
        lower_notional: d(-20),
        upper_notional: d(30),
        status: IntentStatus::Active,
        hypothesis_id: "explicit-signal".into(),
    }
}
fn config() -> InventoryConfig {
    InventoryConfig {
        target_notional: d(0),
        soft_band_notional: d(100),
        hard_min_notional: d(-15),
        hard_max_notional: d(25),
        buy_weight_at_target: Decimal::new(5, 1),
        sell_weight_at_target: Decimal::new(5, 1),
        max_gross_notional: d(200),
    }
}

#[test]
fn epochs_and_validity_are_per_symbol_and_never_infer_neutral() {
    let mut owner = TargetInventory::with_limits(2, 16, 64).unwrap();
    assert!(owner.active("BTC", 10).is_none());
    owner.ingest(intent("BTC", 1)).unwrap();
    assert!(owner.active("BTC", 9).is_none());
    assert_eq!(owner.active("BTC", 10).unwrap().target_notional, d(10));
    assert!(owner.active("ETH", 10).is_none());
    owner.ingest(intent("ETH", 1)).unwrap();
    for epoch in [0, 1] {
        assert!(owner.ingest(intent("BTC", epoch)).is_err());
        assert_eq!(owner.active("BTC", 10).unwrap().epoch, 1);
    }
    let mut paused = intent("BTC", 2);
    paused.status = IntentStatus::Paused;
    owner.ingest(paused).unwrap();
    assert!(owner.active("BTC", 10).is_none());
    let mut invalidated = intent("BTC", 3);
    invalidated.status = IntentStatus::Invalidated;
    owner.ingest(invalidated).unwrap();
    assert!(owner.active("BTC", 10).is_none());
    assert!(owner.ingest(intent("BTC", 2)).is_err());
    owner.ingest(intent("BTC", 4)).unwrap();
    assert_eq!(owner.active("BTC", 10).unwrap().epoch, 4);
    assert_eq!(owner.active("ETH", 10).unwrap().epoch, 1);
    assert!(owner.active("BTC", 19).is_some());
    assert!(owner.active("BTC", 20).is_none());
}

#[test]
fn newer_epoch_cannot_replace_with_older_observation() {
    let mut owner = TargetInventory::with_limits(2, 16, 64).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    let mut stale = intent("BTC", 2);
    stale.observed_at_ns = 9;
    assert!(owner.ingest(stale).is_err());
    assert_eq!(owner.active("BTC", 10).unwrap().epoch, 1);
}

#[test]
fn bounded_symbol_capacity_retains_existing_epoch_tombstones() {
    let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    assert!(owner.ingest(intent("ETH", 1)).is_err());
    let mut paused = intent("BTC", 2);
    paused.status = IntentStatus::Paused;
    owner.ingest(paused).unwrap();
    assert!(owner.ingest(intent("BTC", 1)).is_err());
    assert!(owner.ingest(intent("ETH", 1)).is_err());
    assert!(TargetInventory::with_limits(0, 16, 64).is_err());
}

#[test]
fn expired_intent_cannot_revive_on_clock_rollback() {
    let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    assert!(owner.active("BTC", 20).is_none());
    assert!(owner.active("BTC", 15).is_none());
}

#[test]
fn oversized_identity_is_rejected_without_replacing_epoch() {
    let mut owner = TargetInventory::with_limits(1, 3, 15).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    let mut next = intent("BTC", 2);
    next.hypothesis_id = "x".repeat(16);
    assert!(owner.ingest(next).is_err());
    assert!(owner.ingest(intent("BTCX", 1)).is_err());
    assert_eq!(owner.active("BTC", 10).unwrap().epoch, 1);
    assert!(TargetInventory::with_limits(1, 0, 15).is_err());
}

#[test]
fn invalid_intents_are_rejected_atomically() {
    let mut owner = TargetInventory::with_limits(2, 16, 64).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    let cases: Vec<fn(&mut TargetIntent)> = vec![
        |i| i.symbol.clear(),
        |i| i.hypothesis_id = " ".into(),
        |i| i.epoch = 0,
        |i| i.valid_until_ns = i.observed_at_ns,
        |i| i.valid_until_ns = 9,
        |i| i.lower_notional = d(11),
        |i| i.upper_notional = d(9),
    ];
    for change in cases {
        let mut next = intent("BTC", 2);
        change(&mut next);
        assert!(owner.ingest(next).is_err());
        assert_eq!(owner.active("BTC", 10).unwrap().epoch, 1);
    }
    // Inclusive bands are valid intent, even if the sizer cannot represent them.
    let mut point = intent("BTC", 2);
    point.lower_notional = point.target_notional;
    point.upper_notional = point.target_notional;
    owner.ingest(point).unwrap();
}

#[test]
fn narrower_intent_band_caps_existing_sizer_without_releasing_pending() {
    let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
    let mut narrower = intent("BTC", 1);
    narrower.lower_notional = d(5);
    narrower.upper_notional = d(15);
    owner.ingest(narrower).unwrap();
    let adapted = owner
        .adapt_observed("BTC", 10, &config(), &observed())
        .unwrap();
    assert_eq!(adapted.hard_min_notional, d(5));
    assert_eq!(adapted.hard_max_notional, d(15));
    let state = InventoryState {
        signed_notional: d(10),
        current_gross_notional: d(17),
    };
    let result = maker_inventory::decide_with_pending(
        &adapted,
        &state,
        d(4),
        d(3),
        d(1),
        &QuantityBudget {
            buy_budget: d(100),
            sell_budget: d(100),
        },
        d(1),
        d(1),
        d(1),
    )
    .unwrap();
    assert_eq!(result.buy_quantity, d(1));
    assert_eq!(result.sell_quantity, d(2));
    assert_eq!(state.current_gross_notional, d(17));
}

#[test]
fn adapter_intersects_hard_limits_and_preserves_both_pending_directions() {
    let mut owner = TargetInventory::with_limits(2, 16, 64).unwrap();
    let cfg = config();
    let state = InventoryState {
        signed_notional: d(0),
        current_gross_notional: d(35),
    };
    let budget = QuantityBudget {
        buy_budget: d(100),
        sell_budget: d(100),
    };
    assert!(owner.adapt("BTC", 10, &cfg).is_err());
    owner.ingest(intent("BTC", 1)).unwrap();
    let adapted = owner.adapt_observed("BTC", 10, &cfg, &observed()).unwrap();
    assert_eq!(adapted.target_notional, d(10));
    assert_eq!(adapted.hard_min_notional, d(-15));
    assert_eq!(adapted.hard_max_notional, d(25));
    assert_eq!(adapted.max_gross_notional, cfg.max_gross_notional);
    for epoch in [1, 2] {
        if epoch == 2 {
            let mut switched = intent("BTC", epoch);
            switched.target_notional = d(-5);
            switched.hypothesis_id = "new-signal".into();
            owner.ingest(switched).unwrap();
        }
        let adapted = owner.adapt_observed("BTC", 10, &cfg, &observed()).unwrap();
        let result = maker_inventory::decide_with_pending(
            &adapted,
            &state,
            d(20),
            d(15),
            d(1),
            &budget,
            d(1),
            d(1),
            d(1),
        )
        .unwrap();
        assert!(result.buy_quantity <= d(5));
        assert_eq!(result.sell_quantity, d(0));
    }
    assert_eq!(state.current_gross_notional, d(35));
    assert!(owner.adapt("BTC", 20, &cfg).is_err());
    let mut outside = intent("BTC", 3);
    outside.target_notional = d(30);
    owner.ingest(outside).unwrap();
    assert!(owner.adapt("BTC", 10, &cfg).is_err());
    let mut point = intent("BTC", 4);
    point.lower_notional = d(10);
    point.upper_notional = d(10);
    owner.ingest(point).unwrap();
    assert!(owner.adapt("BTC", 10, &cfg).is_err());
}

#[test]
fn policy_history_survives_neutral_and_paused_and_ignores_spoofed_signs() {
    for sign in [1_i64, -1] {
        for field in 0..6 {
            for claimed in [-1, 0, 1] {
                let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
                let mut initial = intent("BTC", 1);
                initial.target_notional = d(-5 * sign);
                owner.ingest(initial).unwrap();
                let mut neutral = intent("BTC", 2);
                neutral.target_notional = d(0);
                owner.ingest(neutral).unwrap();
                let mut paused = intent("BTC", 3);
                paused.status = IntentStatus::Paused;
                owner.ingest(paused).unwrap();
                let mut next = intent("BTC", 4);
                next.target_notional = d(5 * sign);
                owner.ingest(next).unwrap();
                let mut snapshot = observed();
                snapshot.previous_target_sign = claimed;
                match field {
                    0 => snapshot.remaining_long = Decimal::new(1, 18),
                    1 => snapshot.remaining_short = Decimal::new(1, 18),
                    2 => snapshot.opening_pending_long = Decimal::new(1, 18),
                    3 => snapshot.opening_pending_short = Decimal::new(1, 18),
                    4 => snapshot.close_pending_long = Decimal::new(1, 18),
                    _ => snapshot.close_pending_short = Decimal::new(1, 18),
                }
                assert_eq!(
                    owner.commit_transition("BTC", 10, &snapshot).unwrap(),
                    TransitionPermission::ReduceOnly
                );
                assert_eq!(
                    owner.transition("BTC", 10, &snapshot).unwrap(),
                    TransitionPermission::ReduceOnly
                );
                assert_eq!(
                    owner.commit_transition("BTC", 10, &observed()).unwrap(),
                    TransitionPermission::OpeningAllowed
                );
                let opposing = if sign > 0 {
                    field % 2 == 1
                } else {
                    field % 2 == 0
                };
                assert_eq!(
                    owner.transition("BTC", 10, &snapshot).unwrap(),
                    if opposing {
                        TransitionPermission::ReduceOnly
                    } else {
                        TransitionPermission::OpeningAllowed
                    }
                );
            }
        }
    }
}

#[test]
fn context_commit_is_explicit_and_identity_bound() {
    let ctx = context();
    let mut owner = TargetInventory::with_context(1, 16, 64, vec![ctx.clone()]).unwrap();
    owner.ingest_context(intent("BTC", 1), &ctx).unwrap();
    let mut next = intent("BTC", 2);
    next.target_notional = d(-5);
    owner.ingest_context(next, &ctx).unwrap();
    assert_eq!(
        owner.transition_context(&ctx, 10, &observed()).unwrap(),
        TransitionPermission::OpeningAllowed
    );
    let mut snapshot = observed();
    snapshot.remaining_short = d(1);
    let mut wrong = ctx.clone();
    wrong.member_epoch += 1;
    assert!(owner
        .commit_transition_context(&wrong, 10, &observed())
        .is_err());
    assert_eq!(
        owner.transition_context(&ctx, 10, &snapshot).unwrap(),
        TransitionPermission::ReduceOnly
    );
    assert_eq!(
        owner
            .commit_transition_context(&ctx, 10, &observed())
            .unwrap(),
        TransitionPermission::OpeningAllowed
    );
    assert_eq!(
        owner.transition_context(&ctx, 10, &snapshot).unwrap(),
        TransitionPermission::OpeningAllowed
    );
}

fn context() -> target_inventory::IntentContext {
    target_inventory::IntentContext {
        account_id: "account".into(),
        strategy_id: "strategy".into(),
        currency: "USDT".into(),
        symbol: "BTC".into(),
        instrument_id: "BTCUSDT.BINANCE".into(),
        member_epoch: 7,
    }
}
#[test]
fn base_storage_revalues_without_changing_epoch_and_rejects_quote_adapter() {
    let ctx = context();
    let mut owner = TargetInventory::with_context(1, 16, 64, vec![ctx.clone()]).unwrap();
    owner.ingest_base_context(intent("BTC", 1), &ctx).unwrap();
    let observed = observed();
    let mut hard = config();
    hard.hard_min_notional = d(-10000);
    hard.hard_max_notional = d(10000);
    for price in [d(10), d(20)] {
        let result = owner
            .adapt_base_context_observed(&ctx, 10, &hard, &observed, price)
            .unwrap();
        assert_eq!(result.target_notional, d(10) * price);
    }
    assert_eq!(
        owner.active_base_context(&ctx, 10).unwrap().unwrap().epoch,
        1
    );
    assert!(owner.is_base("BTC"));
    assert!(owner.active_context(&ctx, 10).is_err());
    assert!(owner
        .adapt_context_observed(&ctx, 10, &hard, &observed)
        .is_err());
    owner.ingest_context(intent("BTC", 2), &ctx).unwrap();
    assert!(owner.active_base_context(&ctx, 10).is_err());
}

#[test]
fn bound_owner_rejects_cross_context_without_mutating_intent_or_clock() {
    let ctx = context();
    let mut owner = TargetInventory::with_context(2, 16, 64, vec![ctx.clone()]).unwrap();
    assert!(owner.ingest(intent("BTC", 1)).is_err());
    owner.ingest_context(intent("BTC", 1), &ctx).unwrap();
    let cases: Vec<fn(&mut target_inventory::IntentContext)> = vec![
        |c| c.account_id = "other".into(),
        |c| c.strategy_id = "other".into(),
        |c| c.currency = "USD".into(),
        |c| c.symbol = "ETH".into(),
        |c| c.instrument_id = "other".into(),
        |c| c.member_epoch += 1,
    ];
    for change in cases {
        let mut wrong = ctx.clone();
        change(&mut wrong);
        assert!(owner.ingest_context(intent("BTC", 2), &wrong).is_err());
        assert!(owner.active_context(&wrong, 20).is_err());
        assert!(owner.adapt_context(&wrong, 20, &config()).is_err());
        assert_eq!(owner.active_context(&ctx, 10).unwrap().unwrap().epoch, 1);
    }
    assert!(owner.active("BTC", 20).is_none());
    assert!(owner.adapt("BTC", 20, &config()).is_err());
    assert!(owner
        .adapt_context_observed(&ctx, 10, &config(), &observed())
        .is_ok());
    assert!(owner.active_context(&ctx, 20).unwrap().is_none());
    assert!(owner.active_context(&ctx, 10).unwrap().is_none());
}
#[test]
fn context_constructor_requires_nonempty_consistent_unique_members() {
    assert!(TargetInventory::with_context(2, 16, 64, vec![]).is_err());
    for field in 0..6 {
        let mut c = context();
        match field {
            0 => c.account_id.clear(),
            1 => c.strategy_id.clear(),
            2 => c.currency.clear(),
            3 => c.symbol.clear(),
            4 => c.instrument_id.clear(),
            _ => c.member_epoch = 0,
        }
        assert!(TargetInventory::with_context(2, 16, 64, vec![c]).is_err());
    }
    let c = context();
    assert!(TargetInventory::with_context(2, 16, 64, vec![c.clone(), c.clone()]).is_err());
    let mut other = c.clone();
    other.symbol = "ETH".into();
    other.account_id = "other".into();
    assert!(TargetInventory::with_context(2, 16, 64, vec![c.clone(), other]).is_err());
    let mut owner = TargetInventory::with_context(2, 16, 64, vec![c.clone()]).unwrap();
    let mut eth = c;
    eth.symbol = "ETH".into();
    assert!(owner.ingest_context(intent("ETH", 1), &eth).is_err());
}

#[test]
fn spoofed_previous_sign_cannot_authorize_opposing_exposure() {
    for sign in [1_i64, -1] {
        let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
        let mut initial = intent("BTC", 1);
        initial.target_notional = d(-5 * sign);
        owner.ingest(initial).unwrap();
        let mut next = intent("BTC", 2);
        next.target_notional = d(5 * sign);
        owner.ingest(next).unwrap();
        let mut snapshot = observed();
        snapshot.previous_target_sign = sign as i8;
        if sign > 0 {
            snapshot.remaining_short = d(1);
        } else {
            snapshot.remaining_long = d(1);
        }
        assert_eq!(
            owner.transition("BTC", 10, &snapshot).unwrap(),
            TransitionPermission::ReduceOnly,
            "caller sign cannot erase an actual opposing leg"
        );
    }
}

#[test]
fn unobserved_reversal_cannot_enable_opening() {
    let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
    owner.ingest(intent("BTC", 1)).unwrap();
    let mut opposite = intent("BTC", 2);
    opposite.target_notional = d(-5);
    owner.ingest(opposite).unwrap();
    assert!(
        owner.adapt("BTC", 10, &config()).is_err(),
        "opening adaptation requires an authoritative observed snapshot"
    );
}

#[test]
fn observed_gate_blocks_each_exact_residual_but_allows_same_direction() {
    for sign in [1, -1] {
        let mut owner = TargetInventory::with_limits(1, 16, 64).unwrap();
        let mut initial = intent("BTC", 1);
        initial.target_notional = d(5 * sign as i64);
        owner.ingest(initial).unwrap();
        let mut next = intent("BTC", 2);
        next.target_notional = d(-5 * sign as i64);
        owner.ingest(next).unwrap();
        let mut snapshot = observed();
        snapshot.previous_target_sign = sign;
        assert!(owner
            .adapt_observed("BTC", 10, &config(), &snapshot)
            .is_ok());
        let changes: Vec<fn(&mut ObservedInventory)> = vec![
            |o| o.remaining_long = Decimal::new(1, 18),
            |o| o.remaining_short = Decimal::new(1, 18),
            |o| o.opening_pending_long = Decimal::new(1, 18),
            |o| o.opening_pending_short = Decimal::new(1, 18),
            |o| o.close_pending_long = Decimal::new(1, 18),
            |o| o.close_pending_short = Decimal::new(1, 18),
        ];
        for change in changes {
            let mut dirty = snapshot.clone();
            change(&mut dirty);
            assert_eq!(
                owner.transition("BTC", 10, &dirty).unwrap(),
                TransitionPermission::ReduceOnly
            );
            assert!(owner.adapt_observed("BTC", 10, &config(), &dirty).is_err());
        }
        // A flat permission query must not commit the reversal.
        let mut dirty = snapshot.clone();
        dirty.previous_target_sign = -sign;
        if sign < 0 {
            dirty.remaining_long = d(3);
        } else {
            dirty.remaining_short = d(3);
        }
        assert_eq!(
            owner.transition("BTC", 10, &dirty).unwrap(),
            TransitionPermission::ReduceOnly
        );
        assert_eq!(
            owner.commit_transition("BTC", 10, &snapshot).unwrap(),
            TransitionPermission::OpeningAllowed
        );
        snapshot = dirty;
        assert!(owner
            .adapt_observed("BTC", 10, &config(), &snapshot)
            .is_ok());
        for (epoch, status, target) in [
            (3, IntentStatus::Active, 0),
            (4, IntentStatus::Paused, 10),
            (5, IntentStatus::Invalidated, 10),
        ] {
            let mut next = intent("BTC", epoch);
            next.status = status;
            next.target_notional = d(target);
            owner.ingest(next).unwrap();
            assert_eq!(
                owner.transition("BTC", 10, &snapshot).unwrap(),
                TransitionPermission::ReduceOnly
            );
            assert!(owner
                .adapt_observed("BTC", 10, &config(), &snapshot)
                .is_err());
        }
        snapshot.remaining_long = d(-1);
        assert!(owner.transition("BTC", 10, &snapshot).is_err());
        snapshot = observed();
        snapshot.previous_target_sign = 2;
        assert!(owner.transition("BTC", 10, &snapshot).is_err());
        assert_eq!(
            owner.transition("BTC", 20, &observed()).unwrap(),
            TransitionPermission::ReduceOnly
        );
    }
}

#[test]
fn bound_transition_retains_risk_off_permission_without_opening() {
    let ctx = context();
    let mut owner = TargetInventory::with_context(1, 16, 64, vec![ctx.clone()]).unwrap();
    owner.ingest_context(intent("BTC", 1), &ctx).unwrap();
    let mut snapshot = observed();
    snapshot.previous_target_sign = -1;
    snapshot.remaining_short = d(1);
    assert_eq!(
        owner.transition_context(&ctx, 10, &snapshot).unwrap(),
        TransitionPermission::ReduceOnly
    );
    assert!(owner
        .adapt_context_observed(&ctx, 10, &config(), &snapshot)
        .is_err());
    let mut wrong = ctx.clone();
    wrong.member_epoch += 1;
    assert!(owner.transition_context(&wrong, 20, &snapshot).is_err());
    snapshot.remaining_short = d(0);
    assert_eq!(
        owner.transition_context(&ctx, 10, &snapshot).unwrap(),
        TransitionPermission::OpeningAllowed
    );
    assert!(owner.adapt_context(&ctx, 10, &config()).is_err());
    assert_eq!(
        owner.transition_context(&ctx, 20, &snapshot).unwrap(),
        TransitionPermission::ReduceOnly
    );
    assert_eq!(
        owner.transition_context(&ctx, 10, &snapshot).unwrap(),
        TransitionPermission::ReduceOnly
    );
}
