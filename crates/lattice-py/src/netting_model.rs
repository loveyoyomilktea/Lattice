//! Per-instrument native-call composition for the corrected Target architecture.
//! MMRS alone owns GLFT center, raw rolling signals, volatility and final spread.
//! LATTICE target_inventory produces q* and q_eff; no FairValue or second center.
//! Existing legacy constructor calls remain diagnostics until explicit allocation
//! and NT mark are supplied. Live quote admission must require target_quality VALID.
//! Decision, trade and first-real-QuoteTick sampling clocks remain independent.

use std::collections::VecDeque;

use market_maker_rs::analytics::intensity::{
    FillObservation, IntensityEstimate, OrderIntensityConfig, OrderIntensityEstimator,
};
use market_maker_rs::analytics::order_flow::{OrderFlowAnalyzer, Trade, TradeSide};
use market_maker_rs::analytics::vpin::{VPINCalculator, VPINConfig};
use market_maker_rs::market_state::volatility::VolatilityEstimator;
use market_maker_rs::strategy::adaptive_spread::{
    AdaptiveSpreadCalculator, AdaptiveSpreadConfig, TradeFlowImbalance,
};
use market_maker_rs::strategy::glft::{GLFTConfig, GLFTStrategy};
use market_maker_rs::types::decimal::decimal_sqrt;
use market_maker_rs::Decimal;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

const PRIOR_SOURCE: &str = "APPROVED_PRIOR_UNCALIBRATED_BORROWED";
const VOL_SOURCE: &str = "MMRS_SIMPLE_LOG_RETURN_REAL_1S_BUCKETS";
const CAPACITY: usize = 10_000;
const FIT_WINDOW_MS: u64 = 300_000;
const FIT_TTL_MS: u64 = 30_000;

fn error(e: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(e.to_string())
}
fn parse(value: &str) -> PyResult<Decimal> {
    value.parse::<Decimal>().map_err(error)
}
fn positive(value: &str) -> PyResult<Decimal> {
    let value = parse(value)?;
    if value <= Decimal::ZERO {
        return Err(error("price/size must be positive"));
    }
    Ok(value)
}
fn product(a: Decimal, b: Decimal) -> PyResult<Decimal> {
    a.checked_mul(b).ok_or_else(|| error("Decimal overflow"))
}
fn levels(values: Vec<(String, String)>) -> PyResult<Vec<(Decimal, Decimal)>> {
    if values.is_empty() || values.len() > CAPACITY {
        return Err(error("nonempty bounded depth required"));
    }
    values
        .into_iter()
        .map(|(p, q)| {
            let price = positive(&p)?;
            let size = parse(&q)?;
            if size < Decimal::ZERO {
                return Err(error("negative depth size"));
            }
            Ok((price, size))
        })
        .collect()
}

#[pyclass(name = "NettingModel")]
pub struct PyNettingModel {
    #[pyo3(get)]
    instrument_id: String,
    #[pyo3(get)]
    membership_epoch: u64,
    num_levels: usize,
    z_obi: market_maker_rs::analytics::RollingZScore,
    z_ofi: market_maker_rs::analytics::RollingZScore,
    last_z: (Option<Decimal>, Option<Decimal>),
    gamma: Decimal,
    prior_kappa: Decimal,
    #[pyo3(get)]
    horizon_ms: u64,
    #[pyo3(get)]
    window_ms: u64,
    volatility: VolatilityEstimator,
    // Only estimator inputs, not a second volatility implementation.
    prices: VecDeque<(u64, u64, Decimal)>, // bucket, real timestamp, observed price
    flow: OrderFlowAnalyzer,               // sole native trade history owner, bounded by MMRS
    vpin: VPINCalculator,
    vpin_policy_explicit: bool,
    intensity: OrderIntensityEstimator,
    fit: Option<IntensityEstimate>,
    fit_gap: String,
    last_fill_ms: Option<u64>,
    last_trade_ms: Option<u64>,
    last_quote_ms: Option<u64>,
}

#[pymethods]
impl PyNettingModel {
    #[new]
    #[pyo3(signature = (instrument_id, vpin_bucket_volume=None, vpin_num_buckets=None, membership_epoch=0, num_levels=3))]
    fn new(
        instrument_id: String,
        vpin_bucket_volume: Option<&str>,
        vpin_num_buckets: Option<usize>,
        membership_epoch: u64,
        num_levels: usize,
    ) -> PyResult<Self> {
        if num_levels == 0 || num_levels > 20 {
            return Err(error("num_levels must be between 1 and 20"));
        }
        let vpin_policy_explicit = vpin_bucket_volume.is_some() && vpin_num_buckets.is_some();
        let vpin_bucket_volume = vpin_bucket_volume.unwrap_or("1");
        let vpin_num_buckets = vpin_num_buckets.unwrap_or(50);
        if instrument_id.is_empty() || vpin_num_buckets == 0 || vpin_num_buckets > CAPACITY {
            return Err(error(
                "instrument identity and bounded VPIN buckets required",
            ));
        }
        let prior_kappa = Decimal::from(10_000);
        let intensity_config = OrderIntensityConfig::new(FIT_WINDOW_MS, 30, Decimal::new(2, 1))
            .map_err(error)?
            .with_default_k(prior_kappa / Decimal::from(10_000));
        Ok(Self {
            z_obi: market_maker_rs::analytics::RollingZScore::new(
                instrument_id.clone(),
                10_000,
                30,
                CAPACITY,
            )
            .map_err(error)?,
            z_ofi: market_maker_rs::analytics::RollingZScore::new(
                instrument_id.clone(),
                10_000,
                30,
                CAPACITY,
            )
            .map_err(error)?,
            instrument_id,
            membership_epoch,
            num_levels,
            last_z: (None, None),
            gamma: Decimal::new(5, 1),
            prior_kappa,
            horizon_ms: 3_600_000,
            window_ms: 5_000,
            volatility: VolatilityEstimator::with_annualization_factor(
                decimal_sqrt(Decimal::from(31_536_000)).map_err(error)?,
            ),
            prices: VecDeque::new(),
            flow: OrderFlowAnalyzer::with_max_trades(5_000, CAPACITY),
            vpin: VPINCalculator::new(
                VPINConfig::new(
                    positive(vpin_bucket_volume)?,
                    vpin_num_buckets,
                    Decimal::new(7, 1),
                )
                .map_err(error)?,
            ),
            vpin_policy_explicit,
            intensity: OrderIntensityEstimator::new(intensity_config),
            fit: None,
            fit_gap: "NO_ACCEPTED_TO_FILL_OBSERVATIONS".into(),
            last_fill_ms: None,
            last_trade_ms: None,
            last_quote_ms: None,
        })
    }

    /// Real QuoteTick sampling clock; independent of decision and trade clocks.
    fn observe_price(&mut self, mid: &str, now_ms: u64) -> PyResult<()> {
        let mid = positive(mid)?;
        if self
            .prices
            .back()
            .is_some_and(|(_, last, _)| now_ms < *last)
        {
            return Err(error("backward volatility sample timestamp"));
        }
        let bucket = now_ms / 1000;
        if self
            .prices
            .back()
            .is_some_and(|(previous, _, _)| bucket > previous + 1)
        {
            self.prices.clear(); // unknown intervening returns, not 1s evidence
        }
        if self
            .prices
            .back()
            .is_none_or(|(previous, _, _)| bucket > *previous)
        {
            self.prices.push_back((bucket, now_ms, mid));
        }
        while self
            .prices
            .front()
            .is_some_and(|(old, _, _)| bucket - old > self.window_ms / 1000)
        {
            self.prices.pop_front();
        }
        Ok(())
    }

    #[getter]
    fn gamma(&self) -> String {
        self.gamma.to_string()
    }

    /// is_buyer_maker=true means SELL aggressor (e.g. Binance m=true).
    /// One original MMRS Trade feeds both native flow history and native VPIN.
    fn trade(
        &mut self,
        price: &str,
        size: &str,
        is_buyer_maker: bool,
        now_ms: u64,
    ) -> PyResult<()> {
        let trade = Trade::new(
            positive(price)?,
            positive(size)?,
            if is_buyer_maker {
                TradeSide::Sell
            } else {
                TradeSide::Buy
            },
            now_ms,
        );
        if self.last_trade_ms.is_some_and(|last| now_ms < last) {
            return Err(error("backward trade timestamp"));
        }
        self.vpin.try_add_trade(&trade).map_err(error)?;
        self.flow.cleanup(now_ms);
        self.flow.add_trade(trade);
        self.last_trade_ms = Some(now_ms);
        Ok(())
    }

    /// Canonical caller supplies ORIGINAL acceptance midpoint/order price and
    /// actual accepted/fill timestamps from its existing order tracker. No local
    /// order ledger, simulated acceptance, market-trade-as-fill, or fake fitting.
    /// The binding does not itself subscribe to acceptance/fill events.
    #[pyo3(signature = (original_mid, order_price, accepted_ms, fill_ms, event_id=None, accepted_epoch=None))]
    fn record_fill(
        &mut self,
        original_mid: &str,
        order_price: &str,
        accepted_ms: u64,
        fill_ms: u64,
        event_id: Option<String>,
        accepted_epoch: Option<u64>,
    ) -> PyResult<bool> {
        let identity = match (event_id, accepted_epoch) {
            (Some(id), Some(epoch)) if !id.is_empty() => {
                if epoch != self.membership_epoch {
                    return Err(error("MEMBERSHIP_EPOCH_MISMATCH"));
                }
                Some((id, epoch))
            }
            // Preserve legacy anonymous fixtures only on unbound/default models.
            (None, None) if self.membership_epoch == 0 => None,
            _ => return Err(error("FILL_IDENTITY_REQUIRED")),
        };
        let mid = positive(original_mid)?;
        let price = positive(order_price)?;
        if let Some((id, epoch)) = identity.as_ref() {
            if self.intensity.has_fill_identity(id, *epoch, fill_ms) {
                return Err(error("DUPLICATE_FILL_EVENT"));
            }
        }
        if fill_ms <= accepted_ms || self.last_fill_ms.is_some_and(|t| fill_ms < t) {
            return Err(error("invalid/backward accepted-to-fill timestamps"));
        }
        let distance = price
            .checked_sub(mid)
            .ok_or_else(|| error("distance overflow"))?
            .abs()
            .checked_div(mid)
            .ok_or_else(|| error("distance overflow"))?;
        if distance <= Decimal::ZERO {
            return Err(error("positive fill distance required"));
        }
        let distance_bps = product(distance, Decimal::from(10_000))?;
        self.intensity.cleanup(fill_ms);
        if self.intensity.observation_count() >= CAPACITY {
            return Err(error("native intensity capacity exceeded"));
        }
        let observation = FillObservation::new(distance_bps, fill_ms - accepted_ms, fill_ms);
        if let Some((event_id, epoch)) = identity {
            self.intensity
                .record_fill_identified(event_id, epoch, observation)
                .map_err(error)?;
        } else {
            self.intensity.record_fill(observation);
        }
        self.last_fill_ms = Some(fill_ms);
        // Match existing native contract: one candidate per admitted fill; rejected
        // fits do not advance EWMA. Never estimate again merely to publish a quote.
        let mut candidate = self.intensity.clone();
        self.fit = match candidate.estimate_with_quality(
            fill_ms,
            Decimal::new(6, 1),
            Decimal::new(7, 1),
            Decimal::ONE,
        ) {
            Ok(fit) => {
                self.intensity = candidate;
                self.fit_gap.clear();
                Some(fit)
            }
            Err(e) => {
                self.fit_gap = e.to_string();
                None
            }
        };
        Ok(self.fit.is_some())
    }

    /// Return relative-estimator provenance and absolute Decimal-string geometry.
    #[pyo3(signature = (mid, q, bids, asks, now_ms, capital_allocation=None, mark_price=None, sim_circuit_level=None, observe_features=true))]
    fn quote(
        &mut self,
        py: Python<'_>,
        mid: &str,
        q: &str,
        bids: Vec<(String, String)>,
        asks: Vec<(String, String)>,
        now_ms: u64,
        capital_allocation: Option<&str>,
        mark_price: Option<&str>,
        sim_circuit_level: Option<u8>,
        observe_features: bool,
    ) -> PyResult<Py<PyAny>> {
        let mid = positive(mid)?;
        let q = parse(q)?;
        let bids = levels(bids)?;
        let asks = levels(asks)?;
        if bids.windows(2).any(|w| w[0].0 <= w[1].0)
            || asks.windows(2).any(|w| w[0].0 >= w[1].0)
            || bids[0].0 >= asks[0].0
            || mid < bids[0].0
            || mid > asks[0].0
        {
            return Err(error(
                "unordered/crossed book or midpoint outside best prices",
            ));
        }
        if self.last_quote_ms.is_some_and(|last| now_ms < last) {
            return Err(error("backward quote timestamp"));
        }
        self.last_quote_ms = Some(now_ms);
        self.flow.cleanup(now_ms);
        self.intensity.cleanup(now_ms);
        let stats = self.flow.get_stats(now_ms);
        let flow = TradeFlowImbalance::new(stats.buy_volume, stats.sell_volume);
        let obi = AdaptiveSpreadCalculator::calculate_orderbook_imbalance(&bids, &asks, 0);
        if observe_features {
            self.last_z = (
                self.z_obi
                    .observe(&self.instrument_id, now_ms, obi.imbalance)
                    .map_err(error)?,
                self.z_ofi
                    .observe(&self.instrument_id, now_ms, flow.imbalance)
                    .map_err(error)?,
            );
        }
        let (z_obi, z_ofi) = self.last_z;
        let target = match (capital_allocation, mark_price, z_obi, z_ofi) {
            (Some(capital), Some(mark), Some(obi), Some(ofi)) => Some(
                lattice_adapter::target_inventory::TargetInventory::calculate(
                    q,
                    positive(capital)?,
                    positive(mark)?,
                    obi,
                    ofi,
                )
                .map_err(error)?,
            ),
            (None, None, _, _) => None,
            (Some(_), Some(_), _, _) => None,
            _ => return Err(error("TARGET_CAPITAL_AND_MARK_REQUIRED_TOGETHER")),
        };
        let effective_q = target.as_ref().map_or(q, |value| value.effective);
        let circuit = lattice_adapter::target_inventory::CircuitAction::from_sim(sim_circuit_level);
        let fit = self
            .fit
            .as_ref()
            .filter(|f| now_ms >= f.timestamp && now_ms - f.timestamp <= FIT_TTL_MS);
        let kappa = match fit {
            Some(f) => product(f.k, Decimal::from(10_000))?,
            None => self.prior_kappa,
        };
        let out = PyDict::new(py);
        out.set_item("instrument_id", &self.instrument_id)?;
        out.set_item("as_of_ms", now_ms)?;
        out.set_item("q", effective_q.to_string())?;
        out.set_item(
            "predicted_direction",
            match (z_obi, z_ofi) {
                (Some(obi), Some(ofi)) => Some(
                    lattice_adapter::target_inventory::TargetInventory::predicted_direction(
                        obi, ofi,
                    )
                    .map_err(error)?
                    .to_string(),
                ),
                _ => None,
            },
        )?;
        out.set_item("sim_hs_multiplier", circuit.half_spread_multiplier)?;
        out.set_item(
            "size_boost",
            if circuit.size_boost_enabled { "1" } else { "0" },
        )?;
        out.set_item("mark_price", mark_price)?;
        out.set_item("q_current", q.to_string())?;
        out.set_item("z_obi", z_obi.map(|value| value.to_string()))?;
        out.set_item("z_ofi", z_ofi.map(|value| value.to_string()))?;
        out.set_item(
            "target_inventory",
            target.as_ref().map(|value| value.target.to_string()),
        )?;
        out.set_item(
            "q_eff",
            target.as_ref().map(|value| value.effective.to_string()),
        )?;
        out.set_item(
            "target_quality",
            if target.is_some() {
                "VALID"
            } else {
                "WARMUP_OR_UNWIRED"
            },
        )?;
        out.set_item("gamma", self.gamma.to_string())?;
        out.set_item("horizon_ms", self.horizon_ms)?;
        out.set_item("window_ms", self.window_ms)?;
        out.set_item("prior_source", PRIOR_SOURCE)?;
        out.set_item("prior_as_of_ms", py.None())?; // borrowed prior has no fabricated measurement timestamp
        out.set_item("prior_quality", "UNCALIBRATED")?;
        out.set_item("kappa", kappa.to_string())?;
        out.set_item(
            "kappa_source",
            if fit.is_some() {
                "MMRS_ORDER_INTENSITY_FIT"
            } else {
                PRIOR_SOURCE
            },
        )?;
        out.set_item(
            "kappa_quality",
            if fit.is_some() {
                "VALID"
            } else {
                "UNCALIBRATED"
            },
        )?;
        out.set_item("kappa_sample_count", self.intensity.observation_count())?;
        out.set_item("kappa_as_of_ms", fit.map(|f| f.timestamp))?;
        out.set_item(
            "kappa_fit_gap",
            if self.fit.is_some() && fit.is_none() {
                "STALE_MMRS_FIT"
            } else {
                &self.fit_gap
            },
        )?;
        out.set_item(
            "kappa_fit_confidence",
            fit.map(|f| f.confidence.to_string()),
        )?;
        out.set_item("kappa_fit_r_squared", fit.map(|f| f.r_squared.to_string()))?;
        out.set_item("volatility_source", VOL_SOURCE)?;
        out.set_item("sample_count", self.prices.len())?;
        out.set_item(
            "volatility_as_of_ms",
            self.prices.back().map(|(_, ts, _)| *ts),
        )?;
        out.set_item("volatility", py.None())?;
        out.set_item("volatility_quality", "WARMUP")?;
        out.set_item("r", py.None())?;
        out.set_item("delta_bid_abs", py.None())?;
        out.set_item("delta_ask_abs", py.None())?;
        out.set_item("status", "PENDING_VOLATILITY")?;
        out.set_item("quality", "PENDING")?;
        out.set_item("flow_imbalance", flow.imbalance.to_string())?;
        out.set_item("flow_sample_count", self.flow.trade_count())?;
        out.set_item("orderbook_imbalance", obi.imbalance.to_string())?;
        let vpin = self.vpin.get_vpin();
        let vpin_policy = self.vpin.policy_snapshot(now_ms.saturating_mul(1_000_000));
        out.set_item("vpin", vpin.map(|v| v.to_string()))?;
        out.set_item("vpin_scale", vpin_policy.vpin_scale.to_string())?;
        out.set_item(
            "vpin_hs_multiplier",
            vpin_policy.half_spread_multiplier.to_string(),
        )?;
        out.set_item("vpin_strong_pause", vpin_policy.strong_pause)?;
        out.set_item("vpin_all_cancel", vpin_policy.all_cancel)?;
        out.set_item(
            "vpin_thresholds",
            vpin_policy
                .thresholds
                .map(|values| values.map(|v| v.to_string())),
        )?;
        out.set_item(
            "vpin_quality",
            if vpin.is_some() { "VALID" } else { "WARMUP" },
        )?;
        out.set_item("vpin_source", "MMRS_VPIN_VOLUME_BUCKETS")?;
        out.set_item(
            "vpin_bucket_volume",
            self.vpin.config().bucket_volume.to_string(),
        )?;
        out.set_item("vpin_num_buckets", self.vpin.config().num_buckets)?;
        out.set_item(
            "vpin_policy_source",
            if self.vpin_policy_explicit {
                "EXPLICIT_RUNTIME_BASE_VOLUME_POLICY"
            } else {
                "DEFAULT_UNCALIBRATED_RUNTIME_POLICY"
            },
        )?;
        out.set_item("vpin_completed_buckets", self.vpin.completed_bucket_count())?;
        // MMRS simple sample variance needs >=2 returns, despite its >=2 prices
        // entry guard. Avoid calling its denominator n_returns-1 with n=1.
        if capital_allocation.is_some() && target.is_none() {
            out.set_item("status", "PENDING_RAW_SIGNAL_WINDOW")?;
            return Ok(out.into_any().unbind());
        }
        if self.prices.len() < 3 {
            return Ok(out.into_any().unbind());
        }
        let prices: Vec<Decimal> = self.prices.iter().map(|(_, _, price)| *price).collect();
        let sigma = self.volatility.calculate_simple(&prices).map_err(error)?;
        out.set_item("volatility", sigma.to_string())?;
        if sigma <= Decimal::ZERO {
            out.set_item("volatility_quality", "ZERO_OBSERVED_VARIANCE")?;
            return Ok(out.into_any().unbind()); // GLFT requires positive sigma; no epsilon
        }
        let config = GLFTConfig::new(
            self.gamma,
            kappa,
            Decimal::ZERO,
            self.horizon_ms,
            Decimal::ZERO,
        )
        .map_err(error)?;
        let normalized_r =
            GLFTStrategy::calculate_reservation_price(Decimal::ONE, effective_q, &config, sigma, 0)
                .map_err(error)?;
        let full_width =
            GLFTStrategy::calculate_optimal_spread(&config, sigma, 0).map_err(error)?;
        // VPIN is a toxicity filter, never a second spread formula.
        // GLFT remains the sole base-width owner; admission consumes this flag.
        out.set_item(
            "toxic",
            vpin.is_some_and(|v| v >= self.vpin.config().toxicity_threshold),
        )?;
        let width = full_width;
        let adaptive = AdaptiveSpreadCalculator::new(
            AdaptiveSpreadConfig::new(width, Decimal::TWO, Decimal::new(5, 1), Decimal::new(5, 1))
                .map_err(error)?,
        )
        .calculate_spread(&obi, Some(&flow));
        let final_quote = AdaptiveSpreadCalculator::compose_market(
            mid,
            product(normalized_r, mid)?,
            &adaptive,
            Decimal::new(3, 4),
            vpin_policy.half_spread_multiplier,
            Decimal::from(circuit.half_spread_multiplier),
        )
        .map_err(error)?;
        let r = final_quote.center;
        let bid = final_quote.bid_half_width;
        let ask = final_quote.ask_half_width;
        if r <= Decimal::ZERO || bid <= Decimal::ZERO || ask <= Decimal::ZERO {
            return Err(error("invalid native GLFT geometry"));
        }
        out.set_item("r", r.to_string())?;
        out.set_item("delta_bid_abs", bid.to_string())?;
        out.set_item("delta_ask_abs", ask.to_string())?;
        let layers = market_maker_rs::strategy::quote::layer_prices(r, bid, ask, self.num_levels)
            .map_err(error)?;
        out.set_item(
            "bid_levels",
            layers
                .iter()
                .map(|(bid, _)| bid.to_string())
                .collect::<Vec<_>>(),
        )?;
        out.set_item(
            "ask_levels",
            layers
                .iter()
                .map(|(_, ask)| ask.to_string())
                .collect::<Vec<_>>(),
        )?;
        out.set_item("volatility_quality", "VALID")?;
        out.set_item("status", "READY")?;
        out.set_item(
            "quality",
            if fit.is_some() {
                "MEASURED_WITH_BORROWED_GAMMA_PRIOR"
            } else {
                PRIOR_SOURCE
            },
        )?;
        Ok(out.into_any().unbind())
    }
}
