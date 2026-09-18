use lattice_core::quote_signals::{apply_signal_adjustments, QuoteSignalConfig};
use lattice_core::signals::SignalSnapshot;
use lattice_core::QuotePlan;

fn signals() -> SignalSnapshot {
    SignalSnapshot {
        sequence: 10,
        obi: 0.4,
        ofi: Some(0.2),
        realized_volatility: 0.02,
        queue_pressure: Some(0.5),
    }
}

#[test]
fn signal_adjustments_change_quotes_only_when_explicitly_enabled() {
    let baseline = QuotePlan {
        instrument: "BTCUSDT".to_owned(),
        bid_price: 100.0,
        ask_price: 101.0,
        reservation_price: 100.5,
        spread: 1.0,
        bid_post_only: true,
        ask_post_only: true,
        reduce_only: false,
        source_sequence: 10,
    };
    let disabled =
        apply_signal_adjustments(&baseline, &signals(), &QuoteSignalConfig::default()).unwrap();
    assert_eq!(disabled, baseline);
    let enabled = QuoteSignalConfig {
        obi_reservation_weight: 0.5,
        ofi_reservation_weight: 0.25,
        queue_reservation_weight: 0.1,
        volatility_spread_weight: 0.5,
        queue_size_weight: 0.5,
    };
    let adjusted = apply_signal_adjustments(&baseline, &signals(), &enabled).unwrap();
    assert!(adjusted.reservation_price > baseline.reservation_price);
    assert!(adjusted.spread > baseline.spread);
}

#[test]
fn signal_adjustments_reject_sequence_mismatch() {
    let baseline = QuotePlan {
        instrument: "BTCUSDT".to_owned(),
        bid_price: 100.0,
        ask_price: 101.0,
        reservation_price: 100.5,
        spread: 1.0,
        bid_post_only: true,
        ask_post_only: true,
        reduce_only: false,
        source_sequence: 10,
    };
    let mut current = signals();
    current.sequence = 9;
    assert!(apply_signal_adjustments(
        &baseline,
        &current,
        &QuoteSignalConfig {
            obi_reservation_weight: 1.0,
            ..Default::default()
        }
    )
    .is_err());
}
