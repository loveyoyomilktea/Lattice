//! Local-only, multi-instrument trading behavior and capacity metrics.
//!
//! This module consumes structured records and never performs I/O. Invalid input
//! is rejected before any partial receipt can be returned.
use serde::Serialize;
use std::collections::{BTreeMap, VecDeque};
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FillSide {
    Buy,
    Sell,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Fill {
    pub instrument: String,
    pub side: FillSide,
    pub quantity: f64,
    pub price: f64,
    pub maker: bool,
    pub ts_ns: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OrderAction {
    Refresh,
    Cancel,
    Other,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Order {
    pub instrument: String,
    pub action: OrderAction,
    pub request_weight: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MetricEventKind {
    Request,
    Other,
}

#[derive(Debug, Clone, PartialEq)]
pub struct MetricEvent {
    pub instrument: String,
    pub kind: MetricEventKind,
    pub request_weight: u64,
    pub ts_ns: u64,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct InstrumentMetrics {
    pub gross_exposure: f64,
    pub net_exposure: f64,
    pub inventory_turnover: f64,
    pub holding_duration_ns: u64,
    pub holding_samples: u64,
}

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct MetricsReceipt {
    pub status: &'static str,
    pub maker_fill_ratio: f64,
    pub taker_fill_ratio: f64,
    pub quote_refresh_count: u64,
    pub quote_cancel_count: u64,
    pub request_weight: u64,
    pub instruments: BTreeMap<String, InstrumentMetrics>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct MetricsError(pub String);

impl fmt::Display for MetricsError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}
impl std::error::Error for MetricsError {}

/// Converts either a successful receipt or a validation error to JSON.
/// Errors intentionally contain no calculated/partial metrics.
pub trait FailClosedJson {
    fn fail_closed_json(&self) -> String;
}
impl FailClosedJson for Result<MetricsReceipt, MetricsError> {
    fn fail_closed_json(&self) -> String {
        match self {
            Ok(receipt) => serde_json::to_string(receipt).expect("receipt is serializable"),
            Err(error) => serde_json::json!({"status":"FAIL_CLOSED", "error":error.0}).to_string(),
        }
    }
}

pub fn calculate_trading_metrics(
    fills: &[Fill],
    orders: &[Order],
    events: &[MetricEvent],
) -> Result<MetricsReceipt, MetricsError> {
    let mut per_instrument: BTreeMap<String, Accumulator> = BTreeMap::new();
    let mut maker = 0_u64;
    let mut taker = 0_u64;
    for fill in fills {
        validate_fill(fill)?;
        let acc = per_instrument.entry(fill.instrument.clone()).or_default();
        let notional = fill.quantity * fill.price;
        acc.gross_exposure += notional;
        acc.net_exposure += match fill.side {
            FillSide::Buy => notional,
            FillSide::Sell => -notional,
        };
        acc.traded_quantity += fill.quantity;
        let signed = match fill.side {
            FillSide::Buy => fill.quantity,
            FillSide::Sell => -fill.quantity,
        };
        acc.apply_position(signed, fill.ts_ns);
        if fill.maker {
            maker += 1;
        } else {
            taker += 1;
        }
    }
    let mut refresh = 0_u64;
    let mut cancel = 0_u64;
    let mut request_weight = 0_u64;
    for order in orders {
        if order.instrument.is_empty() {
            return Err(MetricsError("order instrument must not be empty".into()));
        }
        request_weight = request_weight
            .checked_add(order.request_weight)
            .ok_or_else(|| MetricsError("request weight overflow".into()))?;
        match order.action {
            OrderAction::Refresh => refresh += 1,
            OrderAction::Cancel => cancel += 1,
            OrderAction::Other => {}
        }
    }
    for event in events {
        if event.instrument.is_empty() {
            return Err(MetricsError("event instrument must not be empty".into()));
        }
        if !matches!(event.kind, MetricEventKind::Request) {
            continue;
        }
        if event.ts_ns == u64::MAX {
            return Err(MetricsError("event timestamp is invalid".into()));
        }
        request_weight = request_weight
            .checked_add(event.request_weight)
            .ok_or_else(|| MetricsError("request weight overflow".into()))?;
    }
    let total = maker + taker;
    let total_f = total as f64;
    let instruments = per_instrument
        .into_iter()
        .map(|(name, acc)| {
            let turnover = if acc.max_abs_inventory > 0.0 {
                acc.traded_quantity / acc.max_abs_inventory
            } else {
                0.0
            };
            (
                name,
                InstrumentMetrics {
                    gross_exposure: acc.gross_exposure,
                    net_exposure: acc.net_exposure,
                    inventory_turnover: turnover,
                    holding_duration_ns: if acc.holding_quantity > 0.0 {
                        (acc.holding_duration_weighted / acc.holding_quantity) as u64
                    } else {
                        0
                    },
                    holding_samples: acc.holding_samples,
                },
            )
        })
        .collect();
    Ok(MetricsReceipt {
        status: "PASS_LOCAL",
        maker_fill_ratio: if total == 0 {
            0.0
        } else {
            maker as f64 / total_f
        },
        taker_fill_ratio: if total == 0 {
            0.0
        } else {
            taker as f64 / total_f
        },
        quote_refresh_count: refresh,
        quote_cancel_count: cancel,
        request_weight,
        instruments,
    })
}

#[derive(Default)]
struct Accumulator {
    gross_exposure: f64,
    net_exposure: f64,
    traded_quantity: f64,
    max_abs_inventory: f64,
    holding_duration_weighted: f64,
    holding_quantity: f64,
    holding_samples: u64,
    lots: VecDeque<(f64, u64)>,
}
impl Accumulator {
    fn apply_position(&mut self, mut signed: f64, ts: u64) {
        let mut current = self.lots.front().map(|(q, _)| *q).unwrap_or(0.0);
        if signed > 0.0 {
            while signed > 0.0 && current < 0.0 {
                let matched = signed.min(-current);
                if let Some((q, opened)) = self.lots.front_mut() {
                    *q += matched;
                    self.holding_duration_weighted += ts.saturating_sub(*opened) as f64 * matched;
                    self.holding_quantity += matched;
                    self.holding_samples += 1;
                }
                signed -= matched;
                if self
                    .lots
                    .front()
                    .is_some_and(|(q, _)| q.abs() < f64::EPSILON)
                {
                    self.lots.pop_front();
                }
                current = self.lots.front().map(|(q, _)| *q).unwrap_or(0.0);
            }
        } else if signed < 0.0 {
            while signed < 0.0 && current > 0.0 {
                let matched = (-signed).min(current);
                if let Some((q, opened)) = self.lots.front_mut() {
                    *q -= matched;
                    self.holding_duration_weighted += ts.saturating_sub(*opened) as f64 * matched;
                    self.holding_quantity += matched;
                    self.holding_samples += 1;
                }
                signed += matched;
                if self
                    .lots
                    .front()
                    .is_some_and(|(q, _)| q.abs() < f64::EPSILON)
                {
                    self.lots.pop_front();
                }
                current = self.lots.front().map(|(q, _)| *q).unwrap_or(0.0);
            }
        }
        if signed.abs() > f64::EPSILON {
            self.lots.push_back((signed, ts));
        }
        let inventory: f64 = self.lots.iter().map(|(q, _)| q).sum();
        self.max_abs_inventory = self.max_abs_inventory.max(inventory.abs());
    }
}

fn validate_fill(fill: &Fill) -> Result<(), MetricsError> {
    if fill.instrument.is_empty() {
        return Err(MetricsError("fill instrument must not be empty".into()));
    }
    if !fill.quantity.is_finite() || fill.quantity <= 0.0 {
        return Err(MetricsError(
            "fill quantity must be finite and positive".into(),
        ));
    }
    if !fill.price.is_finite() || fill.price <= 0.0 {
        return Err(MetricsError(
            "fill price must be finite and positive".into(),
        ));
    }
    Ok(())
}
