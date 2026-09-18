use lattice_core::risk::{
    plan_startup_admission, StartupAdmissionConfig, StartupAdmissionInput, StartupAdmissionReason,
};

fn input(symbol: &str, quantity: f64) -> StartupAdmissionInput {
    StartupAdmissionInput {
        symbol: symbol.into(),
        desired_quantity: quantity,
        price: 100.0,
        tick_size: 0.01,
        step_size: 0.001,
        min_quantity: 0.001,
        min_notional: 0.1,
        max_notional: 1_000.0,
        current_position: 0.0,
        pending_buy: 0.0,
        pending_sell: 0.0,
        liquidity_notional: 1_000.0,
        volatility: 0.0,
        margin_rate: 1.0,
        correlation_weight: 0.0,
        candidate_is_buy: true,
    }
}

#[test]
fn startup_planner_quantizes_and_admits_partial_budget() {
    let result = plan_startup_admission(
        &[input("BTCUSDT", 0.0129), input("ETHUSDT", 0.001)],
        &StartupAdmissionConfig {
            gross_budget: 1.5,
            net_budget: 1_000.0,
            pending_budget: 1_000.0,
            volatility_budget: 1_000.0,
            concentration_limit: 1.0,
            liquidity_fraction: 1.0,
            available_margin: 1_000.0,
        },
    )
    .unwrap();
    assert_eq!(result.active_symbols, vec!["BTCUSDT", "ETHUSDT"]);
    assert_eq!(
        result.quantities,
        vec![("BTCUSDT".into(), 0.012), ("ETHUSDT".into(), 0.001)]
    );
}

#[test]
fn startup_planner_caps_active_subset_at_twenty_five_symbols() {
    let inputs: Vec<_> = (0..26)
        .map(|index| input(&format!("S{index:02}USDT"), 0.001))
        .collect();
    let result = plan_startup_admission(
        &inputs,
        &StartupAdmissionConfig {
            gross_budget: 1000.0,
            net_budget: 1000.0,
            pending_budget: 1000.0,
            volatility_budget: 1000.0,
            concentration_limit: 1.0,
            liquidity_fraction: 1.0,
            available_margin: 1000.0,
        },
    )
    .unwrap();
    assert_eq!(result.active_symbols.len(), 25);
    assert_eq!(result.rejected[0].0, "S25USDT");
    assert_eq!(
        result.rejected[0].1,
        StartupAdmissionReason::ActiveSymbolBudgetExceeded
    );
}

#[test]
fn startup_planner_rejects_invalid_metadata_fail_closed() {
    let mut bad = input("BTCUSDT", 0.01);
    bad.min_notional = 0.0;
    let result = plan_startup_admission(
        &[bad],
        &StartupAdmissionConfig {
            gross_budget: 100.0,
            net_budget: 100.0,
            pending_budget: 100.0,
            volatility_budget: 100.0,
            concentration_limit: 1.0,
            liquidity_fraction: 1.0,
            available_margin: 100.0,
        },
    )
    .unwrap();
    assert_eq!(
        result.rejected[0].1,
        StartupAdmissionReason::InvalidMetadata
    );
}
