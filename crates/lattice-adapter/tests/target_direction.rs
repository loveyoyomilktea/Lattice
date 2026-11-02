use lattice_adapter::target_inventory::TargetInventory;
use market_maker_rs::Decimal;
#[test]
fn predicted_direction_is_unique_target_signal_projection() {
    assert_eq!(
        TargetInventory::predicted_direction(Decimal::from(2), Decimal::from(-1)).unwrap(),
        Decimal::ONE
    );
    assert_eq!(
        TargetInventory::predicted_direction(Decimal::from(-2), Decimal::ONE).unwrap(),
        -Decimal::ONE
    );
    assert_eq!(
        TargetInventory::predicted_direction(Decimal::ONE, -Decimal::ONE).unwrap(),
        Decimal::ZERO
    );
}
