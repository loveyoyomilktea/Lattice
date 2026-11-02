use lattice_runtime::{AdmissionBlockReason, RuntimeUniverse};

#[test]
fn empty_startup_identity_is_rejected_without_mutating_owner() {
    let mut owner = RuntimeUniverse::new();
    owner.add("EXISTING").unwrap();
    let before = owner.snapshot();
    assert_eq!(owner.add(""), Err(AdmissionBlockReason::ForeignState));
    assert_eq!(owner.snapshot(), before);
    assert!(owner.admit("EXISTING", false).is_ok());
    assert!(owner.member("").is_err());
}

#[test]
fn empty_hot_add_identity_is_rejected_without_mutating_owner() {
    let mut owner = RuntimeUniverse::new();
    owner.add_cold("EXISTING").unwrap();
    let before = owner.snapshot();
    assert_eq!(owner.add_cold(""), Err(AdmissionBlockReason::ForeignState));
    assert_eq!(owner.snapshot(), before);
    assert!(owner.member("").is_err());
}
