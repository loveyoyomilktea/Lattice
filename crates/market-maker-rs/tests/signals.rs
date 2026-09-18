use lattice_core::signals::{
    build_signal_snapshot, compute_multi_level_obi, compute_normalized_ofi, compute_ofi,
    compute_queue_pressure, compute_realized_volatility, BookLevel, BookSnapshot, OfiEvent,
    QueueState, SignalInput, TradeSide,
};

fn book(bid: f64, bid_size: f64, ask: f64, ask_size: f64) -> BookSnapshot {
    BookSnapshot {
        levels: vec![BookLevel {
            bid,
            bid_size,
            ask,
            ask_size,
        }],
        sequence: 1,
        ts_event_ns: 1_000,
    }
}

#[test]
fn multi_level_obi_weights_near_touch_more_heavily() {
    let snapshot = BookSnapshot {
        levels: vec![
            BookLevel {
                bid: 100.0,
                bid_size: 9.0,
                ask: 101.0,
                ask_size: 1.0,
            },
            BookLevel {
                bid: 99.0,
                bid_size: 1.0,
                ask: 102.0,
                ask_size: 9.0,
            },
        ],
        sequence: 1,
        ts_event_ns: 1_000,
    };
    let value = compute_multi_level_obi(&snapshot).unwrap();
    assert!(value > 0.0 && value < 1.0);
}

#[test]
fn ofi_is_directional_and_requires_monotonic_sequence() {
    let events = vec![OfiEvent {
        previous: book(100.0, 2.0, 101.0, 4.0),
        current: BookSnapshot {
            sequence: 2,
            ts_event_ns: 2_000,
            ..book(100.0, 5.0, 101.0, 3.0)
        },
    }];
    assert!(compute_ofi(&events).unwrap() > 0.0);
    let invalid = vec![OfiEvent {
        previous: book(100.0, 2.0, 101.0, 4.0),
        current: BookSnapshot {
            sequence: 0,
            ..book(100.0, 5.0, 101.0, 3.0)
        },
    }];
    assert!(compute_ofi(&invalid).is_err());
}

#[test]
fn normalized_ofi_is_bounded_and_preserves_direction() {
    let events = vec![OfiEvent {
        previous: book(100.0, 2.0, 101.0, 4.0),
        current: BookSnapshot {
            sequence: 2,
            ts_event_ns: 2_000,
            ..book(100.0, 5.0, 101.0, 3.0)
        },
    }];
    let normalized = compute_normalized_ofi(&events).unwrap();
    assert!(normalized > 0.0 && normalized <= 1.0);
}
#[test]
fn realized_volatility_is_non_negative_and_rejects_non_positive_prices() {
    assert!(compute_realized_volatility(&[100.0, 101.0, 99.0]).unwrap() > 0.0);
    assert_eq!(compute_realized_volatility(&[100.0]).unwrap(), 0.0);
    assert!(compute_realized_volatility(&[100.0, 0.0]).is_err());
}

#[test]
fn queue_pressure_is_bounded_and_directional() {
    let state = QueueState {
        own_ahead: 2.0,
        same_side_depth: 10.0,
        opposite_depth: 5.0,
        recent_trade_qty: 1.0,
        recent_trade_side: TradeSide::SameSide,
    };
    let pressure = compute_queue_pressure(&state).unwrap();
    assert!(pressure > 0.0 && pressure <= 1.0);
    let blocked = QueueState {
        own_ahead: 11.0,
        ..state
    };
    assert!(compute_queue_pressure(&blocked).is_err());
}

#[test]
fn signal_snapshot_rejects_stale_market_data() {
    let input = SignalInput {
        book: BookSnapshot {
            ts_event_ns: 1_000,
            ..book(100.0, 5.0, 101.0, 3.0)
        },
        previous_book: None,
        prices: vec![100.0, 101.0],
        queue: None,
    };
    let snapshot = build_signal_snapshot(&input, 1_500, 1_000).unwrap();
    assert!(snapshot.obi > 0.0);
    assert!(build_signal_snapshot(&input, 3_000, 1_000).is_err());
}
