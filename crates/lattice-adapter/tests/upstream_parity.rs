use lattice_adapter::compute_upstream_as_quotes;
use market_maker_upstream::strategy::avellaneda_stoikov::calculate_optimal_quotes;
use rust_decimal::Decimal;

#[test]
fn adapter_preserves_pinned_upstream_as_quote_values_across_vectors() {
    let vectors = [
        (100.0, 0.0, 0.1, 0.2, 3_600_000_u64, 1.5),
        (20_377.0, 2.0, 0.05, 0.35, 1_800_000_u64, 4.0),
        (2_000.0, -1.5, 0.2, 0.15, 900_000_u64, 2.5),
    ];
    for (mid, inventory, gamma, volatility, horizon, intensity) in vectors {
        let direct = calculate_optimal_quotes(
            Decimal::from_f64_retain(mid).unwrap(),
            Decimal::from_f64_retain(inventory).unwrap(),
            Decimal::from_f64_retain(gamma).unwrap(),
            Decimal::from_f64_retain(volatility).unwrap(),
            horizon,
            Decimal::from_f64_retain(intensity).unwrap(),
        )
        .unwrap();
        let adapted =
            compute_upstream_as_quotes(mid, inventory, gamma, volatility, horizon, intensity)
                .unwrap();
        assert!((adapted.bid - direct.0.to_string().parse::<f64>().unwrap()).abs() < 1e-12);
        assert!((adapted.ask - direct.1.to_string().parse::<f64>().unwrap()).abs() < 1e-12);
    }
}
