use lattice_runtime::{AdmissionBlockReason, InstrumentPermit, RuntimeUniverse};

#[test]
fn preload_pause_resume_retains_scope_and_requires_validation() {
    let mut universe = RuntimeUniverse::new();
    universe.add("BTCUSDT").unwrap();
    universe.add("ETHUSDT").unwrap();
    universe.pause("BTCUSDT").unwrap();
    assert_eq!(
        universe.admit("BTCUSDT", false),
        Err(AdmissionBlockReason::PausedInstrument)
    );
    assert_eq!(universe.active_symbols(), vec!["ETHUSDT"]);
    assert_eq!(
        universe.resume("BTCUSDT", false, true),
        Err(AdmissionBlockReason::ForeignState)
    );
    assert_eq!(
        universe.resume("BTCUSDT", true, false),
        Err(AdmissionBlockReason::ForeignState)
    );
    assert_eq!(universe.permit("BTCUSDT"), Ok(InstrumentPermit::Paused));
    universe.resume("BTCUSDT", true, true).unwrap();
    assert_eq!(universe.active_symbols(), vec!["BTCUSDT", "ETHUSDT"]);
    universe.begin_drain("BTCUSDT").unwrap();
    assert_eq!(
        universe.resume("BTCUSDT", true, true),
        Err(AdmissionBlockReason::DrainingInstrument)
    );
}
