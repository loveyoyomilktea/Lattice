use lattice_core::universe::{InstrumentState, Universe, UniverseError};

#[test]
fn removal_requires_draining_and_terminal_reconciliation() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    universe
        .set_state("BTCUSDT.BINANCE", InstrumentState::Draining)
        .unwrap();

    assert_eq!(
        universe.remove_reconciled("BTCUSDT.BINANCE", 1, 0),
        Err(UniverseError::OwnedOrdersRemain)
    );
    assert!(universe.contains("BTCUSDT.BINANCE"));

    assert_eq!(
        universe.remove_reconciled("BTCUSDT.BINANCE", 0, 1),
        Err(UniverseError::NonzeroPositionRemains)
    );
    assert!(universe.contains("BTCUSDT.BINANCE"));

    universe.remove_reconciled("BTCUSDT.BINANCE", 0, 0).unwrap();
    assert!(!universe.contains("BTCUSDT.BINANCE"));
}
