use lattice_adapter::target_inventory::TargetInventory;
use market_maker_rs::Decimal;
use std::str::FromStr;
fn d(s: &str) -> Decimal {
    Decimal::from_str(s).unwrap()
}

#[test]
fn layers_project_native_absolute_widths_without_python_formula() {
    let layers =
        market_maker_rs::strategy::quote::layer_prices(d("10"), d("2"), d("3"), 3).unwrap();
    assert_eq!(
        layers,
        vec![(d("8"), d("13")), (d("6"), d("16")), (d("4"), d("19"))]
    );
    use market_maker_rs::strategy::quote::layer_prices;
    for (r, bid, ask) in [
        ("0", "1", "2"),
        ("-1", "1", "2"),
        ("10", "0", "2"),
        ("10", "-1", "2"),
        ("10", "1", "0"),
        ("10", "1", "-1"),
        ("10", "4", "3"),
        ("3", "1", "2"),
        ("2", "1", "2"),
    ] {
        assert_eq!(
            layer_prices(d(r), d(bid), d(ask), 3),
            Err("LAYER_GEOMETRY_INVALID")
        );
    }
    assert_eq!(
        layer_prices(d("10"), d("1"), d("2"), 0),
        Err("LAYER_GEOMETRY_INVALID")
    );
    assert_eq!(
        layer_prices(d("10"), d("2"), d("3"), 4).unwrap(),
        vec![
            (d("8"), d("13")),
            (d("6"), d("16")),
            (d("4"), d("19")),
            (d("2"), d("22"))
        ]
    );
    assert_eq!(
        layer_prices(d("100.003"), d("0.007"), d("0.011"), 3).unwrap(),
        vec![
            (d("99.996"), d("100.014")),
            (d("99.989"), d("100.025")),
            (d("99.982"), d("100.036"))
        ]
    );
}

#[test]
fn target_clips_projection_not_raw_features_and_uses_single_inventory() {
    let output = TargetInventory::calculate(d("10"), d("1000"), d("100"), d("2"), d("2")).unwrap();
    assert_eq!(output.q_max, d("10"));
    assert_eq!(output.target, d("3"));
    assert_eq!(output.effective, d("7"));
}

#[test]
fn target_mirrors_and_rejects_nonpositive_capital_or_price() {
    let output =
        TargetInventory::calculate(d("-1"), d("1000"), d("100"), d("-2"), d("-2")).unwrap();
    assert_eq!(output.target, d("-3"));
    assert_eq!(output.effective, d("2"));
    assert!(TargetInventory::calculate(d("0"), d("0"), d("100"), d("0"), d("0")).is_err());
    assert!(TargetInventory::calculate(d("0"), d("1000"), d("0"), d("0"), d("0")).is_err());
}
