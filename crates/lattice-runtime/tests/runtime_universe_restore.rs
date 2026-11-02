use lattice_runtime::{RuntimeMemberState, RuntimeUniverse};

#[test]
fn restore_denies_entry_and_preserves_epochs_versions_and_retirement() {
    let mut owner = RuntimeUniverse::new();
    for symbol in ["ACTIVE", "PAUSED", "DRAIN", "REMOVED"] {
        owner.add(symbol).unwrap();
    }
    owner.pause("PAUSED").unwrap();
    owner.begin_drain("DRAIN").unwrap();
    owner.begin_drain("REMOVED").unwrap();
    owner.remove("REMOVED", false).unwrap();
    owner.add_cold("COLD").unwrap();
    owner.add_cold("WARM").unwrap();
    owner.set_warming("WARM").unwrap();
    owner.add_cold("RECOVERY").unwrap();
    owner.recover("RECOVERY").unwrap();
    let snapshot = owner.snapshot();
    let mut restored = RuntimeUniverse::new();
    restored.restore(snapshot.clone()).unwrap();
    assert_eq!(restored.universe_version(), snapshot.universe_version);
    for (symbol, original) in &snapshot.members {
        let member = restored.member(symbol).unwrap();
        let expected = match original.state {
            RuntimeMemberState::Active | RuntimeMemberState::Warming => {
                RuntimeMemberState::Recovery
            }
            state => state,
        };
        assert_eq!(member.state, expected);
        assert_eq!(member.member_epoch, original.member_epoch);
        assert_eq!(member.universe_version, original.universe_version);
        assert!(restored.admit(symbol, false).is_err());
    }
    assert!(restored.permit("ACTIVE").is_err());
    assert!(restored.permit("WARM").is_err());
    assert!(restored.resume("DRAIN", true, true).is_err());
    assert!(restored.add("REMOVED").is_err());
    restored.add_cold("REMOVED").unwrap();
    assert_eq!(restored.member("REMOVED").unwrap().member_epoch, 2);
    assert_eq!(restored.universe_version(), snapshot.universe_version + 1);
    restored.resume("PAUSED", true, true).unwrap();
    assert!(restored.admit("PAUSED", false).is_ok());
}

#[test]
fn restore_rejects_nonfresh_owners_without_mutation() {
    let snapshot = RuntimeUniverse::new().snapshot();
    for state in [
        RuntimeMemberState::Active,
        RuntimeMemberState::Removed,
        RuntimeMemberState::Cold,
    ] {
        let mut owner = RuntimeUniverse::new();
        owner.add("A").unwrap();
        if state == RuntimeMemberState::Removed {
            owner.begin_drain("A").unwrap();
            owner.remove("A", false).unwrap();
        } else if state == RuntimeMemberState::Cold {
            owner.add_cold("B").unwrap();
        }
        let before = owner.snapshot();
        assert!(owner.restore(snapshot.clone()).is_err());
        assert_eq!(owner.snapshot(), before);
    }
}

#[test]
fn restore_validates_entire_snapshot_atomically() {
    let mut source = RuntimeUniverse::new();
    source.add("A").unwrap();
    source.add("B").unwrap();
    let good = source.snapshot();
    for case in 0..10 {
        let mut bad = good.clone();
        match case {
            0 => bad.schema_version = 2,
            1 => bad.universe_version = 0,
            2 => bad.members[1].1.member_epoch = 0,
            3 => bad.members[1].1.universe_version = 0,
            4 => bad.members[1].1.universe_version = 3,
            5 => bad.members[1].0 = "A".into(),
            6 => bad.members[1].0.clear(),
            7 => bad.members[1].1.member_epoch = 3,
            8 => bad.members[1].1.universe_version = 1,
            9 => bad.universe_version = 3,
            _ => unreachable!(),
        }
        let mut owner = RuntimeUniverse::new();
        let before = owner.snapshot();
        assert!(owner.restore(bad).is_err(), "accepted invalid case {case}");
        assert_eq!(owner.snapshot(), before, "partial mutation in case {case}");
        owner.restore(good.clone()).unwrap();
    }
}

#[test]
fn snapshot_includes_removed_tombstones_and_detached_members() {
    let mut owner = RuntimeUniverse::new();
    owner.add("OLD").unwrap();
    owner.begin_drain("OLD").unwrap();
    owner.remove("OLD", false).unwrap();
    owner.add_cold("NEW").unwrap();
    let snapshot = owner.snapshot();
    assert_eq!(snapshot.schema_version, 1);
    assert_eq!(snapshot.universe_version, 4);
    assert_eq!(snapshot.members.len(), 2);
    assert_eq!(snapshot.members[1].0, "OLD");
    assert_eq!(snapshot.members[1].1.state, RuntimeMemberState::Removed);
    owner.set_warming("NEW").unwrap();
    assert_eq!(snapshot.members[0].1.state, RuntimeMemberState::Cold);
}
