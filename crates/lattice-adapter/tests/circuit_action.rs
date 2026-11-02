use lattice_adapter::target_inventory::CircuitAction;
#[test]
fn action_only_consumes_sim_level_and_never_computes_markout() {
    assert_eq!(CircuitAction::from_sim(Some(1)).half_spread_multiplier, 2);
    assert!(!CircuitAction::from_sim(Some(1)).size_boost_enabled);
    assert_eq!(CircuitAction::from_sim(Some(0)).half_spread_multiplier, 1);
    assert!(CircuitAction::from_sim(Some(0)).size_boost_enabled);
    assert!(!CircuitAction::from_sim(None).size_boost_enabled);
}
