use lattice_runtime::venue_quantity_floor;
use rust_decimal::Decimal;
use std::str::FromStr;
fn d(s: &str) -> Decimal {
    Decimal::from_str(s).unwrap()
}
#[test]
fn venue_specific_floor_rounds_up_without_changing_inventory_scale() {
    assert_eq!(
        venue_quantity_floor(d("2"), d("0.1"), d("0.1"), d("5")).unwrap(),
        d("2.5")
    );
    assert_eq!(
        venue_quantity_floor(d("2500"), d("0.001"), d("0.001"), d("20")).unwrap(),
        d("0.008")
    );
    assert_eq!(
        venue_quantity_floor(d("100"), d("1"), d("2"), d("5")).unwrap(),
        d("2")
    );
}
#[test]
fn incomplete_floor_metadata_fails_closed() {
    assert!(venue_quantity_floor(d("0"), d("1"), d("1"), d("5")).is_err());
    assert!(venue_quantity_floor(d("2"), d("0"), d("1"), d("5")).is_err());
}
