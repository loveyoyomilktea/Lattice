//! Typed, fail-closed market-making core.
//!
//! NT RC4 enters through an adapter after this pure Rust boundary is proven.

pub mod admission;
pub mod economics;
pub mod glft;
pub mod inventory;
pub mod markout;
pub mod metrics;
pub mod microstructure;
pub mod quote_signals;
pub mod risk;
pub mod signals;
pub mod testnet;
pub mod universe;

#[derive(Debug, Clone, PartialEq)]
pub struct MarketSnapshot {
    pub instrument: String,
    pub bid_price: f64,
    pub ask_price: f64,
    pub bid_size: f64,
    pub ask_size: f64,
    pub microprice: f64,
    pub imbalance: f64,
    pub sequence: u64,
    pub ts_event_ns: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct InventorySnapshot {
    pub net_position: f64,
    pub mark_price: f64,
    pub max_abs_position: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct AccountSnapshot {
    pub equity: f64,
    pub available_margin: f64,
    pub max_gross_notional: f64,
    pub max_net_notional: f64,
    pub can_trade: bool,
    pub ts_snapshot_ns: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct RiskDecision {
    pub allowed: bool,
    pub reason: &'static str,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OrderSide {
    Buy,
    Sell,
}

#[derive(Debug, Clone, PartialEq)]
pub struct OrderPlan {
    pub instrument: String,
    pub side: OrderSide,
    pub price: f64,
    pub quantity: f64,
    pub post_only: bool,
    pub reduce_only: bool,
    pub source_sequence: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct MetricsEvent {
    pub instrument: String,
    pub event: MetricsEventKind,
    pub value: f64,
    pub ts_event_ns: u64,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MetricsEventKind {
    CapturedSpreadBps,
    MakerFeeBps,
    ExecutionPriceDeviationBps,
    AdverseSelectionBps,
    NetEdgeBps,
}

#[derive(Debug, Clone, PartialEq)]
pub struct QuoteConfig {
    pub gamma: f64,
    pub kappa: f64,
    pub volatility: f64,
    pub horizon_secs: f64,
    pub maker_fee_rate: f64,
    pub tick_size: f64,
    pub min_edge: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct QuotePlan {
    pub instrument: String,
    pub bid_price: f64,
    pub ask_price: f64,
    pub reservation_price: f64,
    pub spread: f64,
    pub bid_post_only: bool,
    pub ask_post_only: bool,
    pub reduce_only: bool,
    pub source_sequence: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub enum QuoteError {
    InvalidMarket(&'static str),
    InvalidInventory(&'static str),
    InvalidAccount(&'static str),
    InvalidConfig(&'static str),
    InsufficientExpectedEdge,
}

pub fn compute_quote_plan(
    market: &MarketSnapshot,
    inventory: &InventorySnapshot,
    config: &QuoteConfig,
) -> Result<QuotePlan, QuoteError> {
    validate_market(market)?;
    validate_inventory(inventory)?;
    validate_config(config)?;

    let risk_shift = inventory.net_position
        * config.gamma
        * config.volatility
        * config.volatility
        * config.horizon_secs;
    let fair_value_shift = market.imbalance * (market.ask_price - market.bid_price) * 0.5;
    let reservation_price = market.microprice + fair_value_shift - risk_shift;

    let risk_premium = config.gamma * config.volatility * config.volatility * config.horizon_secs;
    let adverse_selection = (2.0 / config.gamma) * (1.0 + config.gamma / config.kappa).ln();
    let fee_buffer = 2.0 * config.maker_fee_rate * market.microprice;
    let spread = (risk_premium + adverse_selection).max(fee_buffer + 2.0 * config.min_edge);
    let half_spread = spread / 2.0;
    let bid_price = floor_to_tick(reservation_price - half_spread, config.tick_size);
    let ask_price = ceil_to_tick(reservation_price + half_spread, config.tick_size);

    if bid_price >= ask_price
        || bid_price >= market.ask_price
        || ask_price <= market.bid_price
        || (ask_price - bid_price) < fee_buffer + 2.0 * config.min_edge
    {
        return Err(QuoteError::InsufficientExpectedEdge);
    }

    Ok(QuotePlan {
        instrument: market.instrument.clone(),
        bid_price,
        ask_price,
        reservation_price,
        spread,
        bid_post_only: true,
        ask_post_only: true,
        reduce_only: false,
        source_sequence: market.sequence,
    })
}

fn validate_market(market: &MarketSnapshot) -> Result<(), QuoteError> {
    if market.instrument.is_empty() {
        return Err(QuoteError::InvalidMarket("empty instrument"));
    }
    if !finite_positive(market.bid_price)
        || !finite_positive(market.ask_price)
        || market.bid_price >= market.ask_price
    {
        return Err(QuoteError::InvalidMarket("invalid or crossed book"));
    }
    if !finite_positive(market.bid_size) || !finite_positive(market.ask_size) {
        return Err(QuoteError::InvalidMarket("invalid top-of-book size"));
    }
    if !market.microprice.is_finite() || !(-1.0..=1.0).contains(&market.imbalance) {
        return Err(QuoteError::InvalidMarket("invalid fair-value inputs"));
    }
    Ok(())
}

fn validate_inventory(inventory: &InventorySnapshot) -> Result<(), QuoteError> {
    if !inventory.net_position.is_finite()
        || !finite_positive(inventory.mark_price)
        || !finite_positive(inventory.max_abs_position)
        || inventory.net_position.abs() > inventory.max_abs_position
    {
        return Err(QuoteError::InvalidInventory(
            "invalid or out-of-limit inventory",
        ));
    }
    Ok(())
}

fn validate_config(config: &QuoteConfig) -> Result<(), QuoteError> {
    if !finite_positive(config.gamma)
        || !finite_positive(config.kappa)
        || !finite_positive(config.volatility)
        || !finite_positive(config.horizon_secs)
        || !config.maker_fee_rate.is_finite()
        || config.maker_fee_rate < 0.0
        || !finite_positive(config.tick_size)
        || !finite_positive(config.min_edge)
    {
        return Err(QuoteError::InvalidConfig(
            "non-finite or non-positive parameter",
        ));
    }
    Ok(())
}

pub fn validate_account_snapshot(
    account: &AccountSnapshot,
    now_ns: u64,
    max_age_ns: u64,
) -> Result<(), QuoteError> {
    if !account.equity.is_finite()
        || !account.available_margin.is_finite()
        || !finite_positive(account.max_gross_notional)
        || !finite_positive(account.max_net_notional)
    {
        return Err(QuoteError::InvalidAccount(
            "non-finite or invalid account limits",
        ));
    }
    if account.equity < 0.0 || account.available_margin < 0.0 {
        return Err(QuoteError::InvalidAccount("negative account balance"));
    }
    if !account.can_trade {
        return Err(QuoteError::InvalidAccount("account cannot trade"));
    }
    if now_ns < account.ts_snapshot_ns || now_ns.saturating_sub(account.ts_snapshot_ns) > max_age_ns
    {
        return Err(QuoteError::InvalidAccount("stale account snapshot"));
    }
    Ok(())
}

fn finite_positive(value: f64) -> bool {
    value.is_finite() && value > 0.0
}

fn floor_to_tick(value: f64, tick: f64) -> f64 {
    (value / tick).floor() * tick
}

fn ceil_to_tick(value: f64, tick: f64) -> f64 {
    (value / tick).ceil() * tick
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn computes_a_valid_passive_quote_plan_from_l2_snapshot() {
        let market = MarketSnapshot {
            instrument: "BTCUSDT-PERP.BINANCE".to_string(),
            bid_price: 100.0,
            ask_price: 100.2,
            bid_size: 2.0,
            ask_size: 1.0,
            microprice: 100.13333333333333,
            imbalance: 1.0 / 3.0,
            sequence: 42,
            ts_event_ns: 1_000,
        };
        let inventory = InventorySnapshot {
            net_position: 0.0,
            mark_price: 100.1,
            max_abs_position: 10.0,
        };
        let config = QuoteConfig {
            gamma: 0.1,
            kappa: 1.5,
            volatility: 0.01,
            horizon_secs: 60.0,
            maker_fee_rate: 0.0002,
            tick_size: 0.1,
            min_edge: 0.01,
        };

        let plan = compute_quote_plan(&market, &inventory, &config).expect("valid plan");

        assert_eq!(plan.instrument, market.instrument);
        assert!(plan.bid_price < market.ask_price);
        assert!(plan.ask_price > market.bid_price);
        assert!(plan.bid_price < plan.ask_price);
        assert!(plan.bid_post_only);
        assert!(plan.ask_post_only);
        assert!(!plan.reduce_only);
        assert_eq!(plan.source_sequence, 42);
    }

    #[test]
    fn accepts_a_fresh_tradable_account_snapshot() {
        let account = AccountSnapshot {
            equity: 1_000.0,
            available_margin: 800.0,
            max_gross_notional: 10_000.0,
            max_net_notional: 2_000.0,
            can_trade: true,
            ts_snapshot_ns: 1_000,
        };

        assert!(validate_account_snapshot(&account, 1_500, 1_000).is_ok());
    }

    #[test]
    fn rejects_a_stale_account_snapshot_before_quote_admission() {
        let account = AccountSnapshot {
            equity: 1_000.0,
            available_margin: 800.0,
            max_gross_notional: 10_000.0,
            max_net_notional: 2_000.0,
            can_trade: true,
            ts_snapshot_ns: 1_000,
        };

        assert_eq!(
            validate_account_snapshot(&account, 2_001, 1_000),
            Err(QuoteError::InvalidAccount("stale account snapshot"))
        );
    }

    #[test]
    fn rejects_an_account_that_cannot_trade() {
        let account = AccountSnapshot {
            equity: 1_000.0,
            available_margin: 800.0,
            max_gross_notional: 10_000.0,
            max_net_notional: 2_000.0,
            can_trade: false,
            ts_snapshot_ns: 1_000,
        };

        assert_eq!(
            validate_account_snapshot(&account, 1_100, 1_000),
            Err(QuoteError::InvalidAccount("account cannot trade"))
        );
    }
}
