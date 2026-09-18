use lattice_core::universe::{InstrumentState, Universe, UniverseError};

#[test]
fn universe_supports_runtime_add_and_remove_with_per_instrument_state() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    universe
        .add("ETHUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    assert_eq!(universe.len(), 2);
    assert!(!universe.is_empty());
    assert_eq!(
        universe.state("BTCUSDT.BINANCE"),
        Some(InstrumentState::Active)
    );
    universe
        .set_state("BTCUSDT.BINANCE", InstrumentState::Draining)
        .unwrap();
    universe.remove("BTCUSDT.BINANCE").unwrap();
    assert!(!universe.contains("BTCUSDT.BINANCE"));
    assert_eq!(
        universe.state("ETHUSDT.BINANCE"),
        Some(InstrumentState::Active)
    );
}

#[test]
fn active_instrument_cannot_be_removed_before_draining() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    assert_eq!(
        universe.remove("BTCUSDT.BINANCE"),
        Err(UniverseError::MustDrainBeforeRemoval)
    );
    assert!(universe.contains("BTCUSDT.BINANCE"));
}

#[test]
fn instrument_can_enter_draining_before_removal() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    universe
        .set_state("BTCUSDT.BINANCE", InstrumentState::Draining)
        .unwrap();
    assert_eq!(
        universe.state("BTCUSDT.BINANCE"),
        Some(InstrumentState::Draining)
    );
    universe.remove("BTCUSDT.BINANCE").unwrap();
    assert!(!universe.contains("BTCUSDT.BINANCE"));
}

#[test]
fn duplicate_add_and_unknown_remove_fail_without_mutation() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    assert_eq!(
        universe.add("BTCUSDT.BINANCE", InstrumentState::Draining),
        Err(UniverseError::AlreadyExists)
    );
    assert_eq!(universe.len(), 1);
    assert_eq!(
        universe.remove("ETHUSDT.BINANCE"),
        Err(UniverseError::NotFound)
    );
    assert_eq!(universe.len(), 1);
}

#[test]
fn failed_transaction_keeps_previous_universe_unchanged() {
    let mut universe = Universe::new();
    universe
        .add("BTCUSDT.BINANCE", InstrumentState::Active)
        .unwrap();
    let result =
        universe.apply_transaction(&[("ETHUSDT.BINANCE", true), ("BTCUSDT.BINANCE", true)]);
    assert_eq!(result, Err(UniverseError::AlreadyExists));
    assert_eq!(universe.len(), 1);
    assert!(universe.contains("BTCUSDT.BINANCE"));
    assert!(!universe.contains("ETHUSDT.BINANCE"));
}
