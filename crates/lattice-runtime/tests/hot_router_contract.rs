use lattice_runtime::lifecycle::CanonicalLifecycleRouter;

fn router() -> CanonicalLifecycleRouter {
    CanonicalLifecycleRouter::new(
        vec![("A".into(), "I".into()), ("B".into(), "J".into())],
        "S".into(),
    )
    .unwrap()
}

#[test]
fn unversioned_finish_cannot_mutate_readded_member() {
    let mut r = router();
    r.retire_instrument("A").unwrap();
    r.register_instrument("A", "I", 2).unwrap();
    assert!(r.finish("A").is_err());
    assert!(r.entry_allowed("A"));
}

#[test]
fn maker_entry_roles_obey_sticky_account_block() {
    for role in ["BID_ENTRY", "ASK_ENTRY"] {
        let mut r = router();
        r.block("foreign risk".into());
        assert!(r.register("A", "entry", role).is_err());
        assert!(r.register("A", "flat", "FLATTEN").is_ok());
    }
}

#[test]
fn historical_order_epoch_is_observable_and_cannot_finish_current_epoch() {
    let mut r = router();
    r.register_cycle("A", "old", "ENTRY", 4).unwrap();
    r.retire_instrument("A").unwrap();
    r.register_instrument("A", "I", 2).unwrap();
    r.register("A", "new", "ENTRY").unwrap();
    assert_eq!(
        r.route_identity("I", "old", "S").unwrap(),
        ("A".into(), "ENTRY".into(), 4, 1)
    );
    assert_eq!(r.route_identity("I", "new", "S").unwrap().3, 2);
    assert!(r.finish_epoch("A", 1).is_err());
    assert!(r.entry_allowed("A"));
    r.finish_epoch("A", 2).unwrap();
    assert!(!r.entry_allowed("A"));
    let snapshot = r.snapshot();
    assert_eq!(snapshot.order_epochs.get("old"), Some(&1));
    assert_eq!(snapshot.order_epochs.get("new"), Some(&2));
}

#[test]
fn readd_requires_fresh_epoch_and_preserves_old_identity() {
    let mut r = router();
    r.register_cycle("A", "old", "ENTRY", 4).unwrap();
    r.retire_instrument("A").unwrap();
    assert!(r.register_instrument("A", "I", 1).is_err());
    r.register_instrument("A", "I", 2).unwrap();
    assert!(r.entry_allowed("A"));
    assert_eq!(r.member_epoch("A").unwrap(), 2);
    assert_eq!(r.route_info("I", "old", "S").unwrap().2, 4);
    r.register_cycle("A", "new", "ENTRY", 1).unwrap();
    assert!(!r.all_terminal());
}

#[test]
fn retired_members_are_excluded_from_current_aggregate() {
    let mut r = router();
    r.register("A", "old", "ENTRY").unwrap();
    r.retire_instrument("A").unwrap();
    let result = r.aggregate_terminal(vec![(
        "B".into(),
        true,
        "".into(),
        "".into(),
        None,
        true,
        true,
    )]);
    assert_eq!(result.symbols, vec!["B"]);
    assert!(result.all_terminal);
    assert_eq!(r.route("I", "old", "S").unwrap().0, "A");
    r.finish("B").unwrap();
    assert!(r.all_terminal());
}
