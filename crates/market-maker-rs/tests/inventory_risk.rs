use lattice_core::inventory::{InventoryAction, InventoryRisk, InventoryState};

#[test]
fn long_inventory_reduces_risk_on_sell_and_blocks_buy_at_hard_limit() {
    let risk = InventoryRisk::new(0.0, 0.5, 1.0).unwrap();
    assert_eq!(risk.classify(0.25), InventoryState::SoftBand);
    assert_eq!(
        risk.action(0.25, InventoryAction::Sell),
        InventoryState::TargetZone
    );
    assert_eq!(
        risk.action(1.0, InventoryAction::Buy),
        InventoryState::Emergency
    );
}

#[test]
fn short_inventory_reduces_risk_on_buy() {
    let risk = InventoryRisk::new(0.0, 0.5, 1.0).unwrap();
    assert_eq!(risk.classify(-0.25), InventoryState::SoftBand);
    assert_eq!(
        risk.action(-0.25, InventoryAction::Buy),
        InventoryState::TargetZone
    );
    assert_eq!(
        risk.action(-1.0, InventoryAction::Sell),
        InventoryState::Emergency
    );
}

#[test]
fn invalid_inventory_configuration_fails_closed() {
    assert!(InventoryRisk::new(0.0, 1.0, 0.5).is_err());
    assert!(InventoryRisk::new(f64::NAN, 0.5, 1.0).is_err());
}
