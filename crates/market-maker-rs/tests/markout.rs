use lattice_core::markout::{adverse_selection_bps, MarkoutError, MarkoutSide};

#[test]
fn buy_fill_followed_by_lower_reference_price_has_positive_adverse_selection() {
    let value = adverse_selection_bps(MarkoutSide::Buy, 100.0, 99.5).unwrap();
    assert!((value - 50.0).abs() < 1e-12);
}

#[test]
fn sell_fill_followed_by_higher_reference_price_has_positive_adverse_selection() {
    let value = adverse_selection_bps(MarkoutSide::Sell, 100.0, 100.5).unwrap();
    assert!((value - 50.0).abs() < 1e-12);
}

#[test]
fn favorable_post_fill_move_has_zero_adverse_selection() {
    assert_eq!(
        adverse_selection_bps(MarkoutSide::Buy, 100.0, 100.5).unwrap(),
        0.0
    );
    assert_eq!(
        adverse_selection_bps(MarkoutSide::Sell, 100.0, 99.5).unwrap(),
        0.0
    );
}

#[test]
fn invalid_markout_inputs_fail_closed() {
    assert_eq!(
        adverse_selection_bps(MarkoutSide::Buy, f64::NAN, 100.0),
        Err(MarkoutError::NonFinite)
    );
}
