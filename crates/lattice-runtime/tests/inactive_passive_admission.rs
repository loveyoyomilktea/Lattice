use lattice_runtime::RuntimeUniverse;

#[test]
fn inactive_passive_reduce_only_requires_current_epoch_and_eligible_state() {
    let mut u = RuntimeUniverse::new();
    u.add("A").unwrap();
    let epoch = u.member("A").unwrap().member_epoch;
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_err());
    u.pause("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_ok());
    assert!(u.admit("A", false).is_err());
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, false, true)
        .is_err());
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, false)
        .is_err());
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch + 1, true, true)
        .is_err());
    assert!(u
        .admit_inactive_passive_reduce_only("unknown", epoch, true, true)
        .is_err());
    u.begin_drain("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_ok());
    assert!(u.admit("A", false).is_err());
    u.remove_observed("A", 0, 0).unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_err());
    u.add_cold("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_err());
    let new_epoch = u.member("A").unwrap().member_epoch;
    assert!(u
        .admit_inactive_passive_reduce_only("A", new_epoch, true, true)
        .is_err());
    u.set_warming("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", new_epoch, true, true)
        .is_err());
    u.recover("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", new_epoch, true, true)
        .is_err());
    u.begin_drain("A").unwrap();
    assert!(u
        .admit_inactive_passive_reduce_only("A", epoch, true, true)
        .is_err());
    assert!(u
        .admit_inactive_passive_reduce_only("A", new_epoch, true, true)
        .is_ok());
}
