use lattice_core::admission::{admit_quote, AdmissionError};
use lattice_core::economics::EconomicsInput;
use lattice_core::risk::ExposureInput;
use lattice_core::{OrderPlan, OrderSide};

fn order() -> OrderPlan {
    OrderPlan {
        instrument: "BTCUSDT-PERP.BINANCE".into(),
        side: OrderSide::Buy,
        price: 100.0,
        quantity: 0.001,
        post_only: true,
        reduce_only: false,
        source_sequence: 1,
    }
}

fn exposure() -> ExposureInput {
    ExposureInput {
        current_position: 0.0,
        pending_buy: 0.0,
        pending_sell: 0.0,
        candidate_quantity: 0.001,
        candidate_is_buy: true,
        mark_price: 100.0,
        max_gross_notional: 1.0,
        max_net_notional: 1.0,
    }
}

#[test]
fn admission_accepts_only_maker_order_with_risk_and_positive_edge() {
    let economics = EconomicsInput {
        captured_spread_bps: 8.0,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 1.0,
        adverse_selection_bps: 3.0,
    };
    assert!(admit_quote(&order(), &exposure(), &economics).is_ok());
}

#[test]
fn admission_rejects_non_positive_edge_before_execution() {
    let economics = EconomicsInput {
        captured_spread_bps: 2.0,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 0.5,
        adverse_selection_bps: 1.0,
    };
    assert_eq!(
        admit_quote(&order(), &exposure(), &economics),
        Err(AdmissionError::EconomicsRejected)
    );
}

#[test]
fn admission_rejects_risk_limit_before_execution() {
    let mut risk = exposure();
    risk.max_net_notional = 0.05;
    let economics = EconomicsInput {
        captured_spread_bps: 8.0,
        maker_fee_bps: 2.0,
        execution_price_deviation_bps: 1.0,
        adverse_selection_bps: 3.0,
    };
    assert_eq!(
        admit_quote(&order(), &risk, &economics),
        Err(AdmissionError::RiskRejected)
    );
}
