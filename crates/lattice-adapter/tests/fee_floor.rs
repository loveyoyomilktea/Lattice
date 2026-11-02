use market_maker_rs::strategy::adaptive_spread::HalfSpreadFloor;
use market_maker_rs::Decimal;
use std::str::FromStr;
fn d(s: &str) -> Decimal {
    Decimal::from_str(s).unwrap()
}
#[test]
fn independent_adaptive_halves_never_breach_fee_floor() {
    let (bid, ask) = HalfSpreadFloor::apply(d("100"), d("0.001"), d("0.1")).unwrap();
    assert_eq!(bid, d("0.025"));
    assert_eq!(ask, d("0.1"));
    assert!(HalfSpreadFloor::apply(d("100"), d("-1"), d("0.1")).is_err());
}
