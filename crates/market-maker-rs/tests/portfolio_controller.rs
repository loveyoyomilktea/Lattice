use lattice_core::risk::{
    evaluate_portfolio_risk, PortfolioRiskConfig, PortfolioRiskInput, RiskDecisionReason,
};

fn input(symbol: &str, position: f64, candidate: f64, buy: bool) -> PortfolioRiskInput {
    PortfolioRiskInput {
        symbol: symbol.to_owned(),
        current_position: position,
        pending_buy: 0.0,
        pending_sell: 0.0,
        candidate_quantity: candidate,
        candidate_is_buy: buy,
        mark_price: 100.0,
        liquidity_notional: 1_000.0,
        volatility: 0.1,
        margin_rate: 0.1,
        correlation_weight: 1.0,
    }
}

fn config() -> PortfolioRiskConfig {
    PortfolioRiskConfig {
        gross_budget: 100.0,
        net_budget: 100.0,
        pending_budget: 50.0,
        volatility_budget: 20.0,
        per_symbol_concentration_limit: 0.75,
        liquidity_fraction: 0.5,
        available_margin: 1_000.0,
    }
}

#[test]
fn dynamic_budget_caps_each_symbol_and_reports_all_utilizations() {
    let result = evaluate_portfolio_risk(&[input("BTC", 0.0, 0.1, true)], &config()).unwrap();
    assert_eq!(result.decision, RiskDecisionReason::Allowed);
    assert!((result.gross_notional - 10.0).abs() < 1e-12);
    assert!(result.utilization.gross > 0.0);
    assert!(result.utilization.pending > 0.0);
    assert!(result.utilization.volatility > 0.0);
    assert!(result.symbol_budgets[0].1 <= 75.0);
}

#[test]
fn gross_rejects_hedged_portfolio_even_when_net_is_zero() {
    let mut a = input("BTC", 0.0, 0.6, true);
    let mut b = input("ETH", 0.0, 0.6, false);
    a.liquidity_notional = 10_000.0;
    b.liquidity_notional = 10_000.0;
    let result = evaluate_portfolio_risk(&[a, b], &config()).unwrap();
    assert_eq!(result.decision, RiskDecisionReason::GrossExceeded);
    assert_eq!(result.net_notional, 0.0);
}

#[test]
fn invalid_controller_input_fails_closed() {
    let mut bad = input("BTC", 0.0, 0.1, true);
    bad.volatility = f64::NAN;
    let result = evaluate_portfolio_risk(&[bad], &config());
    assert_eq!(
        result,
        Err(lattice_core::risk::RiskLimitError::InvalidInput)
    );
}

#[test]
fn maker_quote_permission_requires_allowed_risk_and_emits_receipt() {
    let request = lattice_core::risk::QuotePermissionRequest {
        risk: input("BTC", 0.0, 0.1, true),
        post_only: true,
        reduce_only: false,
        stationary_glft_overlay: None,
    };
    let permission = lattice_core::risk::admit_quote_permission(&request, &config()).unwrap();
    assert!(permission.allowed);
    assert_eq!(
        permission.reason,
        lattice_core::risk::QuotePermissionReason::Allowed
    );
    assert_eq!(
        permission.receipt,
        "quote_permission:v1:allowed:BTC:buy:0.1"
    );
}

#[test]
fn over_budget_risk_increasing_maker_quote_is_rejected() {
    let request = lattice_core::risk::QuotePermissionRequest {
        risk: input("BTC", 0.0, 2.0, true),
        post_only: true,
        reduce_only: false,
        stationary_glft_overlay: None,
    };
    let permission = lattice_core::risk::admit_quote_permission(&request, &config()).unwrap();
    assert!(!permission.allowed);
    assert_eq!(
        permission.reason,
        lattice_core::risk::QuotePermissionReason::RiskRejected
    );
}

#[test]
fn reducing_quote_can_be_allowed_when_existing_risk_is_over_budget() {
    let request = lattice_core::risk::QuotePermissionRequest {
        risk: input("BTC", 2.0, 0.5, false),
        post_only: true,
        reduce_only: true,
        stationary_glft_overlay: None,
    };
    let permission = lattice_core::risk::admit_quote_permission(&request, &config()).unwrap();
    assert!(permission.allowed);
    assert_eq!(
        permission.reason,
        lattice_core::risk::QuotePermissionReason::ReduceOnlyAllowed
    );
}

#[test]
fn stationary_overlay_is_explicit_and_default_off() {
    let request = lattice_core::risk::QuotePermissionRequest {
        risk: input("BTC", 0.0, 0.1, true),
        post_only: true,
        reduce_only: false,
        stationary_glft_overlay: None,
    };
    let permission = lattice_core::risk::admit_quote_permission(&request, &config()).unwrap();
    assert!(!permission.stationary_glft_applied);
}
