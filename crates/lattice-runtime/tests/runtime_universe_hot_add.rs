use lattice_runtime::{RuntimeMemberState, RuntimeUniverse};

#[test]
fn hot_add_is_cold_until_explicit_activation() {
    let mut universe = RuntimeUniverse::new();
    assert_eq!(universe.add_cold("NEW").unwrap(), 1);
    assert_eq!(
        universe.member("NEW").unwrap().state,
        RuntimeMemberState::Cold
    );
    assert!(!universe.admit("NEW", false).is_ok());

    universe.set_warming("NEW").unwrap();
    assert!(!universe.admit("NEW", false).is_ok());
    assert!(universe.activate("NEW", false).is_err());
    universe.activate("NEW", true).unwrap();
    assert!(universe.admit("NEW", false).is_ok());
    assert_eq!(
        universe.member("NEW").unwrap().state,
        RuntimeMemberState::Active
    );
}

#[test]
fn remove_preserves_tombstone_identity_and_version() {
    let mut universe = RuntimeUniverse::new();
    universe.add("OLD").unwrap();
    universe.begin_drain("OLD").unwrap();
    universe.remove_observed("OLD", 0, 0).unwrap();

    assert_eq!(
        universe.member("OLD").unwrap().state,
        RuntimeMemberState::Removed
    );
    assert!(universe.permit("OLD").is_err());
    assert!(universe.universe_version() >= 3);
}
