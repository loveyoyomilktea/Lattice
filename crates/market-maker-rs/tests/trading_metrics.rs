use lattice_core::metrics::{
    calculate_trading_metrics, FailClosedJson, Fill, FillSide, MetricEvent, MetricEventKind, Order,
    OrderAction,
};

fn fill(
    instrument: &str,
    side: FillSide,
    quantity: f64,
    price: f64,
    maker: bool,
    ts_ns: u64,
) -> Fill {
    Fill {
        instrument: instrument.into(),
        side,
        quantity,
        price,
        maker,
        ts_ns,
    }
}

#[test]
fn aggregates_maker_taker_and_per_instrument_exposure() {
    let receipt = calculate_trading_metrics(
        &[
            fill("BTCUSDT", FillSide::Buy, 2.0, 100.0, true, 1),
            fill("BTCUSDT", FillSide::Sell, 1.0, 110.0, false, 11),
            fill("ETHUSDT", FillSide::Sell, 3.0, 20.0, true, 5),
        ],
        &[],
        &[],
    )
    .unwrap();
    assert_eq!(receipt.maker_fill_ratio, 2.0 / 3.0);
    assert_eq!(receipt.taker_fill_ratio, 1.0 / 3.0);
    assert_eq!(receipt.instruments["BTCUSDT"].gross_exposure, 310.0);
    assert_eq!(receipt.instruments["BTCUSDT"].net_exposure, 90.0);
    assert_eq!(receipt.instruments["ETHUSDT"].net_exposure, -60.0);
}

#[test]
fn computes_fifo_holding_duration_and_turnover() {
    let receipt = calculate_trading_metrics(
        &[
            fill("BTCUSDT", FillSide::Buy, 2.0, 100.0, true, 10),
            fill("BTCUSDT", FillSide::Sell, 1.0, 110.0, true, 20),
            fill("BTCUSDT", FillSide::Sell, 1.0, 120.0, true, 40),
        ],
        &[],
        &[],
    )
    .unwrap();
    assert_eq!(receipt.instruments["BTCUSDT"].holding_duration_ns, 20);
    assert_eq!(receipt.instruments["BTCUSDT"].inventory_turnover, 2.0);
}

#[test]
fn counts_quote_refresh_cancel_and_request_weight() {
    let receipt = calculate_trading_metrics(
        &[],
        &[
            Order {
                instrument: "BTCUSDT".into(),
                action: OrderAction::Refresh,
                request_weight: 1,
            },
            Order {
                instrument: "BTCUSDT".into(),
                action: OrderAction::Cancel,
                request_weight: 2,
            },
        ],
        &[MetricEvent {
            instrument: "BTCUSDT".into(),
            kind: MetricEventKind::Request,
            request_weight: 5,
            ts_ns: 1,
        }],
    )
    .unwrap();
    assert_eq!(receipt.quote_refresh_count, 1);
    assert_eq!(receipt.quote_cancel_count, 1);
    assert_eq!(receipt.request_weight, 8);
}

#[test]
fn invalid_input_returns_fail_closed_json_receipt() {
    let result = calculate_trading_metrics(
        &[fill("BTCUSDT", FillSide::Buy, f64::NAN, 100.0, true, 1)],
        &[],
        &[],
    );
    assert!(result.is_err());
    let json = result.fail_closed_json();
    assert!(json.contains("FAIL_CLOSED"));
    assert!(json.contains("finite"));
}
