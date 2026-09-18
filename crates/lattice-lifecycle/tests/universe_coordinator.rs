use lattice_core::universe::InstrumentState;
use lattice_lifecycle::universe_coordinator::{UniverseCoordinator, UniverseUpdateError};

#[test]
fn coordinator_drains_then_removes_only_after_clean_reconciliation() {
    let mut coordinator = UniverseCoordinator::new();
    coordinator.add("BTCUSDT.BINANCE").unwrap();
    coordinator.begin_remove("BTCUSDT.BINANCE").unwrap();
    assert_eq!(
        coordinator.state("BTCUSDT.BINANCE"),
        Some(InstrumentState::Draining)
    );
    assert_eq!(
        coordinator.finalize_remove("BTCUSDT.BINANCE", 1, 0),
        Err(UniverseUpdateError::OrdersRemain)
    );
    assert!(coordinator.contains("BTCUSDT.BINANCE"));
    coordinator
        .finalize_remove("BTCUSDT.BINANCE", 0, 0)
        .unwrap();
    assert!(!coordinator.contains("BTCUSDT.BINANCE"));
}

#[test]
fn coordinator_does_not_mutate_on_failed_remove() {
    let mut coordinator = UniverseCoordinator::new();
    coordinator.add("BTCUSDT.BINANCE").unwrap();
    assert_eq!(
        coordinator.finalize_remove("BTCUSDT.BINANCE", 0, 0),
        Err(UniverseUpdateError::NotDraining)
    );
    assert_eq!(
        coordinator.state("BTCUSDT.BINANCE"),
        Some(InstrumentState::Active)
    );
}
