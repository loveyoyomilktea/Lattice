use lattice_core::testnet::{
    evaluate_preflight, PositionMode, PreflightError, PreflightInput, PreflightStatus,
};

fn valid() -> PreflightInput {
    PreflightInput {
        environment: "TESTNET".into(),
        can_trade: true,
        expected_position_mode: PositionMode::Hedge,
        actual_position_mode: PositionMode::Hedge,
        requested_symbols_available: true,
        open_orders: 0,
        nonzero_positions: 0,
        metadata_valid: true,
    }
}

#[test]
fn preflight_allows_order_enabled_only_when_remote_state_is_clean() {
    assert_eq!(
        evaluate_preflight(&valid()).unwrap(),
        PreflightStatus::Allowed
    );
}

#[test]
fn preflight_blocks_nonempty_remote_orders_or_positions() {
    let mut orders = valid();
    orders.open_orders = 1;
    assert_eq!(
        evaluate_preflight(&orders),
        Err(PreflightError::OpenOrdersRemain)
    );

    let mut positions = valid();
    positions.nonzero_positions = 1;
    assert_eq!(
        evaluate_preflight(&positions),
        Err(PreflightError::NonzeroPositionsRemain)
    );
}

#[test]
fn preflight_blocks_environment_permission_mode_and_metadata_mismatch() {
    let mut input = valid();
    input.environment = "LIVE".into();
    assert_eq!(
        evaluate_preflight(&input),
        Err(PreflightError::WrongEnvironment)
    );

    let mut input = valid();
    input.can_trade = false;
    assert_eq!(evaluate_preflight(&input), Err(PreflightError::CannotTrade));

    let mut input = valid();
    input.actual_position_mode = PositionMode::Netting;
    assert_eq!(
        evaluate_preflight(&input),
        Err(PreflightError::HedgeModeMismatch)
    );

    let mut input = valid();
    input.metadata_valid = false;
    assert_eq!(
        evaluate_preflight(&input),
        Err(PreflightError::InvalidMetadata)
    );
}
