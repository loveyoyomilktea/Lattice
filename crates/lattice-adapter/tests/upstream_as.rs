use lattice_adapter::compute_upstream_as_quotes;

#[test]
fn adapts_the_pinned_upstream_as_model_without_execution_side_effects() {
    let quote = compute_upstream_as_quotes(100.0, 0.0, 0.1, 0.2, 3_600_000, 1.5)
        .expect("valid upstream A&S quote");

    assert!(quote.bid < 100.0);
    assert!(quote.ask > 100.0);
    assert!(quote.bid < quote.ask);
    assert!(quote.post_only);
    assert!(!quote.reduce_only);
}

#[test]
fn rejects_non_finite_adapter_inputs_before_upstream_call() {
    let result = compute_upstream_as_quotes(f64::NAN, 0.0, 0.1, 0.2, 3_600_000, 1.5);
    assert!(result.is_err());
}
