use lattice_runtime::{RuntimeMemberState, RuntimeUniverse};

#[test]
fn rejected_transitions_leave_version_and_member_unchanged() {
    let mut u = RuntimeUniverse::new();
    u.add_cold("A").unwrap();
    let before = u.member("A").unwrap();
    let version = u.universe_version();
    assert!(u.activate("A", false).is_err());
    assert_eq!(u.universe_version(), version);
    assert_eq!(u.member("A").unwrap(), before);
    assert!(u.set_warming("UNKNOWN").is_err());
    assert_eq!(u.universe_version(), version);
    u.set_warming("A").unwrap();
    let version = u.universe_version();
    assert!(u.set_warming("A").is_err());
    assert_eq!(u.universe_version(), version);
    assert!(u.recover("UNKNOWN").is_err());
    assert_eq!(u.universe_version(), version);
}

#[test]
fn removed_member_can_rejoin_with_a_new_epoch() {
    let mut u = RuntimeUniverse::new();
    u.add("A").unwrap();
    let first = u.member("A").unwrap().member_epoch;
    u.begin_drain("A").unwrap();
    u.remove_observed("A", 0, 0).unwrap();
    assert!(u.add_cold("A").is_ok());
    let current = u.member("A").unwrap();
    assert_eq!(current.state, RuntimeMemberState::Cold);
    assert_eq!(current.member_epoch, first + 1);
    assert!(u.admit("A", false).is_err());
}

#[test]
fn cold_candidate_can_be_cancelled_through_drain() {
    let mut u = RuntimeUniverse::new();
    u.add_cold("A").unwrap();
    u.begin_drain("A").unwrap();
    assert_eq!(u.member("A").unwrap().state, RuntimeMemberState::Draining);
    assert!(u.admit("A", false).is_err());
    assert!(u.resume("A", true, true).is_err());
    u.remove_observed("A", 0, 0).unwrap();
    assert_eq!(u.member("A").unwrap().state, RuntimeMemberState::Removed);
}

#[test]
fn retired_risk_recovery_revokes_tombstone_without_reusing_entry_permit() {
    let mut u = RuntimeUniverse::new();
    u.add("A").unwrap();
    u.begin_drain("A").unwrap();
    u.remove("A", false).unwrap();
    let epoch = u.member("A").unwrap().member_epoch;
    u.recover("A").unwrap();
    assert_eq!(u.member("A").unwrap().state, RuntimeMemberState::Recovery);
    assert_eq!(u.member("A").unwrap().member_epoch, epoch);
    assert!(u.admit("A", false).is_err());
    assert!(u.add_cold("A").is_err());
}

#[test]
fn recovery_revokes_entry_without_affecting_other_members() {
    let mut u = RuntimeUniverse::new();
    u.add("A").unwrap();
    u.add("B").unwrap();
    u.recover("A").unwrap();
    assert_eq!(u.member("A").unwrap().state, RuntimeMemberState::Recovery);
    assert!(u.admit("A", false).is_err());
    assert_eq!(u.active_symbols(), vec!["B"]);
    assert!(u.admit("B", false).is_ok());
    assert!(u.resume("A", true, true).is_err());
}
