use lattice_core::risk::{
    check_projected_exposure, check_projected_portfolio_exposure, ExposureInput,
    PortfolioExposureInput, RiskLimitError,
};

#[test]
fn accepts_projected_exposure_inside_gross_and_net_limits() {
    let input = ExposureInput {
        current_position: 0.001,
        pending_buy: 0.001,
        pending_sell: 0.0,
        candidate_quantity: 0.001,
        candidate_is_buy: true,
        mark_price: 100.0,
        max_gross_notional: 1.0,
        max_net_notional: 1.0,
    };
    assert!(check_projected_exposure(&input).is_ok());
}

#[test]
fn rejects_candidate_that_exceeds_projected_net_limit() {
    let input = ExposureInput {
        current_position: 0.005,
        pending_buy: 0.002,
        pending_sell: 0.0,
        candidate_quantity: 0.004,
        candidate_is_buy: true,
        mark_price: 100.0,
        max_gross_notional: 2.0,
        max_net_notional: 1.0,
    };
    assert_eq!(
        check_projected_exposure(&input),
        Err(RiskLimitError::NetNotionalExceeded)
    );
}

#[test]
fn missing_or_invalid_mark_fails_closed() {
    let input = ExposureInput {
        current_position: 0.0,
        pending_buy: 0.0,
        pending_sell: 0.0,
        candidate_quantity: 0.001,
        candidate_is_buy: true,
        mark_price: f64::NAN,
        max_gross_notional: 1.0,
        max_net_notional: 1.0,
    };
    assert_eq!(
        check_projected_exposure(&input),
        Err(RiskLimitError::InvalidMark)
    );
}

#[test]
fn combines_gross_and_net_exposure_across_instruments() {
    let inputs = [
        PortfolioExposureInput {
            current_position: 0.0,
            pending_buy: 0.005,
            pending_sell: 0.0,
            candidate_quantity: 0.005,
            candidate_is_buy: true,
            mark_price: 100.0,
        },
        PortfolioExposureInput {
            current_position: 0.0,
            pending_buy: 0.0,
            pending_sell: 0.005,
            candidate_quantity: 0.005,
            candidate_is_buy: false,
            mark_price: 100.0,
        },
    ];
    let projected = check_projected_portfolio_exposure(&inputs, 2.0, 0.01).unwrap();
    assert!((projected.gross_notional - 2.0).abs() < 1e-12);
    assert!(projected.net_notional.abs() < 1e-12);
}

#[test]
fn rejects_portfolio_when_gross_limit_is_exceeded_even_if_net_is_hedged() {
    let inputs = [
        PortfolioExposureInput {
            current_position: 0.0,
            pending_buy: 0.0,
            pending_sell: 0.0,
            candidate_quantity: 0.02,
            candidate_is_buy: true,
            mark_price: 100.0,
        },
        PortfolioExposureInput {
            current_position: 0.0,
            pending_buy: 0.0,
            pending_sell: 0.0,
            candidate_quantity: 0.02,
            candidate_is_buy: false,
            mark_price: 100.0,
        },
    ];
    assert_eq!(
        check_projected_portfolio_exposure(&inputs, 3.0, 0.01),
        Err(RiskLimitError::GrossNotionalExceeded)
    );
}
