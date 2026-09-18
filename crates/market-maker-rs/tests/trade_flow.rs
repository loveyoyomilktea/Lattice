use lattice_core::signals::{
    compute_signed_trade_flow, estimate_fill_probability, TradeEvent, TradeSide,
};

#[test]
fn signed_trade_flow_is_directional_and_bounded() {
    let events = vec![
        TradeEvent {
            quantity: 3.0,
            side: TradeSide::SameSide,
        },
        TradeEvent {
            quantity: 1.0,
            side: TradeSide::OppositeSide,
        },
    ];
    let flow = compute_signed_trade_flow(&events).unwrap();
    assert_eq!(flow, 0.5);
}

#[test]
fn fill_probability_requires_valid_intensity_and_horizon() {
    assert!(estimate_fill_probability(2.0, 1.0).unwrap() > 0.0);
    assert!(estimate_fill_probability(2.0, 1.0).unwrap() < 1.0);
    assert!(estimate_fill_probability(-1.0, 1.0).is_err());
    assert!(estimate_fill_probability(1.0, -1.0).is_err());
}
