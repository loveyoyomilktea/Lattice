use lattice_core::microstructure::{imbalance, microprice};

#[test]
fn computes_microprice_weighted_by_opposite_top_size() {
    let value = microprice(100.0, 2.0, 100.2, 1.0).expect("valid top of book");
    assert!((value - 100.13333333333333).abs() < 1e-12);
}

#[test]
fn computes_top_of_book_imbalance() {
    let value = imbalance(2.0, 1.0).expect("valid sizes");
    assert!((value - (1.0 / 3.0)).abs() < 1e-12);
}

#[test]
fn rejects_invalid_top_of_book_inputs() {
    assert!(microprice(100.2, 1.0, 100.0, 1.0).is_err());
    assert!(microprice(100.0, 0.0, 100.2, 1.0).is_err());
    assert!(imbalance(f64::NAN, 1.0).is_err());
}
