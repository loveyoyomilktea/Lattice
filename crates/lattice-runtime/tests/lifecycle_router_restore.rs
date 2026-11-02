use lattice_runtime::lifecycle::CanonicalLifecycleRouter;

#[test]
fn invalid_snapshots_never_change_the_source_or_erase_history() {
    let mut source = CanonicalLifecycleRouter::new(
        vec![("A".into(), "I".into()), ("B".into(), "J".into())],
        "S".into(),
    )
    .unwrap();
    source.register_cycle("A", "old", "ENTRY", 8).unwrap();
    source.retire_instrument("A").unwrap();
    let good = source.snapshot();
    for case in 0..22 {
        let mut bad = good.clone();
        match case {
            0 => bad.schema_version = 2,
            1 => bad.strategy_id.clear(),
            2 => bad.instruments.clear(),
            3 => {
                bad.instruments.insert("".into(), "C".into());
            }
            4 => {
                bad.instruments.insert("K".into(), "A".into());
            }
            5 => bad.active_symbols.push("UNKNOWN".into()),
            6 => bad.active_symbols.push("B".into()),
            7 => bad.terminal.push("UNKNOWN".into()),
            8 => bad.terminal.push("A".into()),
            9 => bad.terminal.clear(),
            10 => {
                bad.epochs.remove("A");
            }
            11 => {
                bad.epochs.insert("UNKNOWN".into(), 1);
            }
            12 => {
                bad.epochs.insert("A".into(), 0);
            }
            13 => bad.cycles.clear(),
            14 => {
                bad.cycles.insert("ghost".into(), 1);
            }
            15 => {
                bad.cycles.insert("old".into(), 0);
            }
            16 => bad.order_epochs.clear(),
            17 => {
                bad.order_epochs.insert("ghost".into(), 1);
            }
            18 => {
                bad.order_epochs.insert("old".into(), 0);
            }
            19 => {
                bad.order_epochs.insert("old".into(), 2);
            }
            20 => {
                bad.orders.get_mut("old").unwrap().0 = "UNKNOWN".into();
            }
            21 => {
                bad.orders.get_mut("old").unwrap().1 = "UNKNOWN".into();
            }
            _ => unreachable!(),
        }
        assert!(
            CanonicalLifecycleRouter::from_snapshot(bad).is_err(),
            "case {case}"
        );
        assert_eq!(source.snapshot(), good);
    }
    let mut restored = CanonicalLifecycleRouter::from_snapshot(good.clone()).unwrap();
    let mut expected = good;
    expected.recovery_required = true;
    assert_eq!(restored.snapshot(), expected);
    assert_eq!(
        restored.route_identity("I", "old", "S").unwrap(),
        ("A".into(), "ENTRY".into(), 8, 1)
    );
}

#[test]
fn recovery_requires_authorization_and_preserves_block_and_cleanup() {
    let mut source =
        CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
    source.block("account risk".into());
    let mut restored = CanonicalLifecycleRouter::from_snapshot(source.snapshot()).unwrap();
    let before = restored.snapshot();
    assert!(restored.allow_recovery(false).is_err());
    assert_eq!(restored.snapshot(), before);
    restored
        .register_cycle("A", "cleanup", "FLATTEN", 3)
        .unwrap();
    restored.allow_recovery(true).unwrap();
    assert!(!restored.entry_allowed("A"));
    assert_eq!(
        restored.snapshot().account_block.as_deref(),
        Some("account risk")
    );
    assert_eq!(restored.route_info("I", "cleanup", "S").unwrap().2, 3);
    let again = CanonicalLifecycleRouter::from_snapshot(restored.snapshot()).unwrap();
    assert!(again.snapshot().recovery_required);
}
