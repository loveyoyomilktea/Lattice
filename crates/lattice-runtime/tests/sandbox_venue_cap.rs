use lattice_runtime::*;
use rust_decimal::Decimal;
fn rules() -> VenueRuleSnapshot {
    VenueRuleSnapshot {
        symbol: "A".into(),
        trading: true,
        price: Decimal::from(100),
        step_size: Decimal::ONE,
        min_quantity: Decimal::ONE,
        venue_min_notional: Decimal::ONE,
        project_min_notional: Decimal::ONE,
        max_notional_value: None,
        max_quantity: Some(Decimal::from(10)),
        min_price: Some(Decimal::ONE),
        max_price: Some(Decimal::from(1000)),
        current_position_notional: Decimal::from(500),
        pending_notional: Decimal::from(200),
    }
}
#[test]
fn sandbox_cap_not_applicable_preserves_other_checks() {
    let mut r = rules();
    assert!(!admit_order(&r, Decimal::ONE).admitted);
    assert!(
        admit_order_with_cap_applicability(&r, Decimal::ONE, OrderAdmissionPurpose::Opening, false)
            .admitted
    );
    r.pending_notional = Decimal::from(-1);
    assert_eq!(
        admit_order_with_cap_applicability(&r, Decimal::ONE, OrderAdmissionPurpose::Opening, false)
            .reason,
        Some(OrderAdmissionBlockReason::InvalidExposure)
    );
    r.pending_notional = Decimal::ZERO;
    r.trading = false;
    assert!(
        !admit_order_with_cap_applicability(
            &r,
            Decimal::ONE,
            OrderAdmissionPurpose::Opening,
            false
        )
        .admitted
    );
}
