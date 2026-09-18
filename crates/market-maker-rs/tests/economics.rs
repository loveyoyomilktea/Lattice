use lattice_core::economics::{calculate_net_edge, EconomicsError, EconomicsInput};

#[test]
fn net_edge_keeps_fee_price_deviation_and_adverse_selection_separate() {
    let input = EconomicsInput {
        captured_spread_bps: 8.0,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 1.0,
        adverse_selection_bps: 3.0,
    };
    let result = calculate_net_edge(&input).unwrap();
    assert_eq!(result.captured_spread_bps, 8.0);
    assert_eq!(result.maker_fee_bps, 2.0);
    assert_eq!(result.execution_price_deviation_bps, 1.0);
    assert_eq!(result.adverse_selection_bps, 3.0);
    assert_eq!(result.net_edge_bps, 2.0);
}

#[test]
fn negative_net_edge_is_explicitly_rejected() {
    let input = EconomicsInput {
        captured_spread_bps: 2.0,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 0.5,
        adverse_selection_bps: 1.0,
    };
    assert_eq!(
        calculate_net_edge(&input),
        Err(EconomicsError::NonPositiveNetEdge)
    );
}

#[test]
fn non_finite_economics_fail_closed() {
    let input = EconomicsInput {
        captured_spread_bps: f64::NAN,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 0.0,
        adverse_selection_bps: 0.0,
    };
    assert_eq!(calculate_net_edge(&input), Err(EconomicsError::NonFinite));
}
