use lattice_core::glft::{apply_glft_terminal_adjustment, GlftEnhancementConfig, PenaltyFunction};

fn baseline() -> lattice_core::QuotePlan {
    lattice_core::QuotePlan {
        instrument: "BTCUSDT".to_string(),
        bid_price: 99.5,
        ask_price: 100.5,
        reservation_price: 100.0,
        spread: 1.0,
        bid_post_only: true,
        ask_post_only: true,
        reduce_only: false,
        source_sequence: 1,
    }
}

#[test]
fn glft_is_disabled_by_default_and_preserves_as_quote() {
    let config = GlftEnhancementConfig::default();
    let adjusted = apply_glft_terminal_adjustment(&baseline(), 2.0, 0.2, &config).unwrap();
    assert_eq!(adjusted, baseline());
}

#[test]
fn glft_terminal_penalty_shifts_reservation_against_inventory() {
    let config = GlftEnhancementConfig {
        enabled: true,
        terminal_penalty: 0.5,
        terminal_time_ms: 1_000,
        current_time_ms: 500,
        penalty_function: PenaltyFunction::Linear,
    };
    let adjusted = apply_glft_terminal_adjustment(&baseline(), 2.0, 0.2, &config).unwrap();
    assert!(adjusted.reservation_price < baseline().reservation_price);
    assert_eq!(adjusted.spread, baseline().spread);
    assert!(adjusted.bid_post_only && adjusted.ask_post_only);
}

#[test]
fn glft_exponential_matches_upstream_second_order_approximation() {
    let config = GlftEnhancementConfig {
        enabled: true,
        terminal_penalty: 1.0,
        terminal_time_ms: 1_000,
        current_time_ms: 500,
        penalty_function: PenaltyFunction::Exponential,
    };
    let adjusted = apply_glft_terminal_adjustment(&baseline(), 1.0, 0.2, &config).unwrap();
    assert!((adjusted.reservation_price - 99.375).abs() < 1e-12);
}

#[test]
fn glft_rejects_invalid_configuration_and_inputs() {
    let bad = GlftEnhancementConfig {
        enabled: true,
        terminal_penalty: -1.0,
        ..Default::default()
    };
    assert!(apply_glft_terminal_adjustment(&baseline(), 1.0, 0.2, &bad).is_err());
    let bad_inventory = apply_glft_terminal_adjustment(
        &baseline(),
        f64::NAN,
        0.2,
        &GlftEnhancementConfig::default(),
    );
    assert!(bad_inventory.is_err());
}
