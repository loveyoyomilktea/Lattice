use lattice_runtime::{
    admit_order, AdmissionBlockReason, InstrumentPermit, OrderAdmissionBlockReason,
    RuntimeUniverse, VenueRuleSnapshot,
};
use rust_decimal::Decimal;

#[test]
fn runtime_universe_fail_closed_for_unknown_duplicate_draining_and_foreign_state() {
    let mut universe = RuntimeUniverse::new();
    assert_eq!(
        universe.permit("BTCUSDT"),
        Err(AdmissionBlockReason::UnknownInstrument)
    );
    assert_eq!(universe.add("BTCUSDT"), Ok(()));
    assert_eq!(
        universe.add("BTCUSDT"),
        Err(AdmissionBlockReason::DuplicateInstrument)
    );
    assert_eq!(universe.permit("BTCUSDT"), Ok(InstrumentPermit::Active));
    assert_eq!(universe.begin_drain("BTCUSDT"), Ok(()));
    assert_eq!(
        universe.admit("BTCUSDT", false),
        Err(AdmissionBlockReason::DrainingInstrument)
    );
    assert_eq!(
        universe.admit("BTCUSDT", true),
        Err(AdmissionBlockReason::ForeignState)
    );
}

fn venue_rules() -> VenueRuleSnapshot {
    VenueRuleSnapshot {
        symbol: "BTCUSDT".to_string(),
        trading: true,
        price: Decimal::from_str_exact("50000").unwrap(),
        step_size: Decimal::from_str_exact("0.0001").unwrap(),
        min_quantity: Decimal::from_str_exact("0.0001").unwrap(),
        venue_min_notional: Decimal::from_str_exact("50").unwrap(),
        project_min_notional: Decimal::from_str_exact("10").unwrap(),
        max_notional_value: Some(Decimal::from_str_exact("1000").unwrap()),
        max_quantity: Some(Decimal::from_str_exact("10").unwrap()),
        min_price: Some(Decimal::from_str_exact("1").unwrap()),
        max_price: Some(Decimal::from_str_exact("100000").unwrap()),
        current_position_notional: Decimal::ZERO,
        pending_notional: Decimal::ZERO,
    }
}

#[test]
fn venue_rule_admission_accepts_fresh_valid_quantity() {
    let decision = admit_order(&venue_rules(), Decimal::from_str_exact("0.001").unwrap());
    assert!(decision.admitted);
    assert_eq!(decision.notional, Decimal::from_str_exact("50").unwrap());
}

#[test]
fn venue_rule_admission_rejects_project_floor_and_step_violations() {
    let mut rules = venue_rules();
    rules.project_min_notional = Decimal::from_str_exact("60").unwrap();
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::BelowMinimumNotional)
    );

    let decision = admit_order(&venue_rules(), Decimal::from_str_exact("0.00011").unwrap());
    assert_eq!(decision.reason, Some(OrderAdmissionBlockReason::OffStep));
}

#[test]
fn venue_rule_admission_rejects_non_trading_and_projected_cap() {
    let mut rules = venue_rules();
    rules.trading = false;
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::SymbolNotTrading)
    );

    let mut rules = venue_rules();
    rules.current_position_notional = Decimal::from_str_exact("960").unwrap();
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::ProjectedNotionalCap)
    );
}

#[test]
fn venue_rule_admission_rejects_incomplete_or_invalid_quantity_and_price_metadata() {
    let mut rules = venue_rules();
    rules.max_quantity = None;
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::IncompleteMetadata)
    );

    let mut rules = venue_rules();
    rules.min_price = Some(Decimal::from_str_exact("60000").unwrap());
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::PriceOutsideBounds)
    );

    let decision = admit_order(&venue_rules(), Decimal::ZERO);
    assert_eq!(
        decision.reason,
        Some(OrderAdmissionBlockReason::InvalidQuantity)
    );
}

#[test]
fn venue_rule_admission_rejects_negative_exposure() {
    let mut rules = venue_rules();
    rules.current_position_notional = Decimal::from_str_exact("-1").unwrap();
    assert_eq!(
        admit_order(&rules, Decimal::from_str_exact("0.001").unwrap()).reason,
        Some(OrderAdmissionBlockReason::InvalidExposure)
    );
}

#[test]
fn runtime_universe_supports_pause_and_remove_only_after_drain() {
    let mut universe = RuntimeUniverse::new();
    universe.add("BTCUSDT").unwrap();
    assert_eq!(universe.pause("BTCUSDT"), Ok(()));
    assert_eq!(
        universe.admit("BTCUSDT", false),
        Err(AdmissionBlockReason::PausedInstrument)
    );
    assert_eq!(universe.begin_drain("BTCUSDT"), Ok(()));
    assert_eq!(universe.remove("BTCUSDT", false), Ok(()));
    assert_eq!(
        universe.remove("BTCUSDT", false),
        Err(AdmissionBlockReason::UnknownInstrument)
    );
}

#[test]
fn runtime_universe_refuses_remove_with_owned_state() {
    let mut universe = RuntimeUniverse::new();
    universe.add("BTCUSDT").unwrap();
    universe.begin_drain("BTCUSDT").unwrap();
    assert_eq!(
        universe.remove("BTCUSDT", true),
        Err(AdmissionBlockReason::ForeignState)
    );
}

#[test]
fn runtime_universe_remove_observed_state_rejects_owned_orders_or_positions() {
    let mut universe = RuntimeUniverse::new();
    universe.add("BTCUSDT").unwrap();
    universe.begin_drain("BTCUSDT").unwrap();
    assert_eq!(
        universe.remove_observed("BTCUSDT", 1, 0),
        Err(AdmissionBlockReason::ForeignState)
    );
    assert_eq!(
        universe.remove_observed("BTCUSDT", 0, 1),
        Err(AdmissionBlockReason::ForeignState)
    );
    assert_eq!(universe.remove_observed("BTCUSDT", 0, 0), Ok(()));
}
