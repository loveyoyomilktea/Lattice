use market_maker_rs::{risk::RiskLimits, Decimal};
#[test]
fn reduce_only_capacity_does_not_expand_at_cap_or_double_reserve() {
    assert!(RiskLimits::check_reduce_only_capacity(
        Decimal::from(10),
        Decimal::from(-3),
        Decimal::from(7)
    )
    .unwrap());
    assert!(!RiskLimits::check_reduce_only_capacity(
        Decimal::from(10),
        Decimal::from(-4),
        Decimal::from(7)
    )
    .unwrap());
    assert!(!RiskLimits::check_reduce_only_capacity(
        Decimal::from(10),
        Decimal::from(1),
        Decimal::ZERO
    )
    .unwrap());
}
