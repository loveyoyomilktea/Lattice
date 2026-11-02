//! Typed bridge from canonical NT observations to native SIM metrics.
//! No matching engine, synthetic fills, or demo callers are owned here.

use metrics_engine::MicrostructureTracker;
use orderbook_core::types::Side;
use std::collections::{HashMap, VecDeque};

#[derive(Debug, Clone, PartialEq)]
pub enum QuotePlanError {
    InvalidInput(String),
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimAttributionMetrics {
    pub markout_1s: f64,
    pub markout_5s: f64,
    pub markout_30s: f64,
    pub markout_5min: f64,
    pub spread_capture: f64,
    pub adverse_selection: f64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimAttributionMetricsV2 {
    pub markout_values: [Option<f64>; 4],
    pub markout_sample_counts: [u64; 4],
    pub markout_unavailable_counts: [u64; 4],
    pub markout_capacity_rejections: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimMarketSignalLabel {
    pub client_order_id: Option<String>,
    pub horizon_ns: u64,
    pub instrument_id: String,
    pub decision_id: String,
    pub feature_epoch: u64,
    pub observed_ts: u64,
    pub matured_ts: u64,
    pub features: Vec<f64>,
    pub label: Option<f64>,
    pub label_role: &'static str,
    pub execution_calibrated: bool,
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimQuoteObservation {
    pub instrument_id: String,
    pub bid_price: f64,
    pub ask_price: f64,
    pub midpoint: f64,
    pub quoted_spread: f64,
    pub ts_event: u64,
    pub status: &'static str,
    pub metrics: SimAttributionMetrics,
    pub metrics_v2: SimAttributionMetricsV2,
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimFillObservation {
    pub instrument_id: String,
    pub last_px: f64,
    pub last_qty: f64,
    pub order_side: String,
    pub nt_commission: Option<String>,
    pub ts_event: u64,
    pub role: String,
    pub quote_midpoint: f64,
    pub nt_derived_execution_deviation: Option<f64>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct SimAttributionSnapshot {
    pub fail_closed: bool,
    pub history_capacity_rejections: u64,
    pub quote_updates: u64,
    pub quote_duplicate_noops: u64,
    pub quote_out_of_order_rejections: u64,
    pub fill_updates: u64,
    pub metrics: SimAttributionMetrics,
    pub metrics_v2: SimAttributionMetricsV2,
    pub nt_derived_maker_entry_execution_deviation: Option<f64>,
    pub nt_derived_maker_close_execution_deviation: Option<f64>,
    pub nt_derived_flatten_execution_deviation: Option<f64>,
    pub nt_derived_maker_entry_execution_deviation_samples: u64,
    pub nt_derived_maker_close_execution_deviation_samples: u64,
    pub nt_derived_flatten_execution_deviation_samples: u64,
    pub nt_commission_events: Vec<String>,
    pub nt_realized_pnl: Option<String>,
    pub nt_realized_pnl_events: Vec<String>,
    /// Recent NT facts only, not an account ledger; oldest first, maximum 5,000.
    pub nt_fill_history: Vec<SimFillObservation>,
    pub nt_commission_event_count: u64,
    pub nt_commission_retained_count: u64,
    pub nt_fill_retained_count: u64,
    pub nt_realized_pnl_event_count: u64,
    pub nt_realized_pnl_retained_count: u64,
    pub nt_lifetime_commission_events: u64,
    pub nt_lifetime_realized_pnl_events: u64,
    /// Exact decimal diagnostic totals segregated by currency, sorted by currency.
    pub nt_lifetime_commission_totals: Vec<String>,
    pub nt_lifetime_realized_pnl_totals: Vec<String>,
    pub nt_lifetime_commission_unaggregated: u64,
    pub nt_lifetime_realized_pnl_unaggregated: u64,
    /// (instrument_id, base quantity, price * quantity); never mix instruments.
    pub nt_lifetime_fill_volume: Vec<(String, f64, f64)>,
    pub native_owner: &'static str,
}

pub struct SimAttributionBridge {
    fail_closed: bool,
    history_capacity_rejections: u64,
    trackers: HashMap<String, MicrostructureTracker>,
    latest_quotes: HashMap<String, (f64, f64, u64, f64, f64)>,
    quote_updates: u64,
    quote_duplicate_noops: u64,
    quote_out_of_order_rejections: u64,
    fill_updates: u64,
    nt_derived_maker_entry_execution_deviation: LifetimeMean,
    nt_derived_maker_close_execution_deviation: LifetimeMean,
    nt_derived_flatten_execution_deviation: LifetimeMean,
    nt_commission_events: VecDeque<String>,
    nt_realized_pnl_events: VecDeque<String>,
    nt_fill_history: VecDeque<SimFillObservation>,
    nt_commission_totals: LifetimeMoney,
    nt_realized_pnl_totals: LifetimeMoney,
    nt_fill_volume: HashMap<String, (f64, f64)>,
}

impl SimAttributionBridge {
    #[must_use]
    pub fn new() -> Self {
        Self {
            fail_closed: false,
            history_capacity_rejections: 0,
            trackers: HashMap::new(),
            latest_quotes: HashMap::new(),
            quote_updates: 0,
            quote_duplicate_noops: 0,
            quote_out_of_order_rejections: 0,
            fill_updates: 0,
            nt_derived_maker_entry_execution_deviation: LifetimeMean::default(),
            nt_derived_maker_close_execution_deviation: LifetimeMean::default(),
            nt_derived_flatten_execution_deviation: LifetimeMean::default(),
            nt_commission_events: VecDeque::with_capacity(5_000),
            nt_realized_pnl_events: VecDeque::with_capacity(5_000),
            nt_fill_history: VecDeque::with_capacity(SIM_RECENT_HISTORY),
            nt_commission_totals: LifetimeMoney::default(),
            nt_realized_pnl_totals: LifetimeMoney::default(),
            nt_fill_volume: HashMap::new(),
        }
    }

    /// Canonical NT snapshots only; SIM owns the sole bounded paired history.
    pub fn observe_nt_performance(
        &mut self,
        instrument_id: &str,
        epoch: u64,
        ts_ns: u64,
        inventory: f64,
        cumulative_pnl: f64,
    ) -> Result<(), QuotePlanError> {
        if self.fail_closed
            || instrument_id.is_empty()
            || instrument_id.len() > 4096
            || (!self.trackers.contains_key(instrument_id) && self.trackers.len() >= 256)
        {
            return Err(QuotePlanError::InvalidInput(
                "SIM performance identity/capacity".into(),
            ));
        }
        self.trackers
            .entry(instrument_id.to_owned())
            .or_insert_with(MicrostructureTracker::new)
            .observe_nt_inventory_pnl(epoch, ts_ns, inventory, cumulative_pnl)
            .map_err(|e| QuotePlanError::InvalidInput(e.into()))
    }
    pub fn performance_history(
        &self,
        instrument_id: &str,
    ) -> Option<&metrics_engine::performance::InventoryPnlHistory> {
        self.trackers
            .get(instrument_id)
            .map(MicrostructureTracker::inventory_pnl_history)
    }

    /// Read the instrument's canonical SIM fill counter, never bridge-global fills
    /// or paired inventory/PnL observations. No adapter count is maintained.
    pub fn performance_fill_count(&self, instrument_id: &str) -> u64 {
        self.trackers
            .get(instrument_id)
            .map_or(0, MicrostructureTracker::fills_received)
    }

    /// Pure order authentication; call before gap detection or any resolver mutation.
    /// Health/freshness/epoch are certified by the canonical caller before on_quote.
    pub fn check_quote_order(
        &self,
        instrument_id: &str,
        ts_event: u64,
    ) -> Result<(), QuotePlanError> {
        if self.latest_quotes.get(instrument_id).is_some_and(|quote| {
            ts_event < quote.2 || (ts_event == quote.2 && !quote.0.is_finite())
        }) {
            return Err(QuotePlanError::InvalidInput(
                "SIM out-of-order QuoteTick".to_string(),
            ));
        }
        Ok(())
    }

    /// Gap/reset barrier. All pending labels become final unavailable in the
    /// same SIM resolver; the cached quote is unusable until a newer certified tick.
    pub fn invalidate_market(
        &mut self,
        instrument_id: &str,
        asof_ns: u64,
    ) -> Result<(), QuotePlanError> {
        if instrument_id.is_empty() || instrument_id.len() > 4096 {
            return Err(QuotePlanError::InvalidInput(
                "SIM invalid instrument".to_string(),
            ));
        }
        if self
            .latest_quotes
            .get(instrument_id)
            .is_some_and(|quote| asof_ns < quote.2)
        {
            return Err(QuotePlanError::InvalidInput(
                "SIM invalidation time regressed".to_string(),
            ));
        }
        if !self.trackers.contains_key(instrument_id) && self.trackers.len() >= 256 {
            self.fail_closed = true;
            self.history_capacity_rejections += 1;
            return Err(QuotePlanError::InvalidInput(
                "SIM_HISTORY_CAPACITY: invalidation rejected".to_string(),
            ));
        }
        self.trackers
            .entry(instrument_id.to_string())
            .or_insert_with(MicrostructureTracker::new)
            .invalidate_market(asof_ns);
        self.latest_quotes.insert(
            instrument_id.to_string(),
            (f64::NAN, f64::NAN, asof_ns, f64::NAN, f64::NAN),
        );
        Ok(())
    }

    pub fn on_quote(
        &mut self,
        instrument_id: &str,
        bid_price: f64,
        ask_price: f64,
        ts_event: u64,
    ) -> Result<SimQuoteObservation, QuotePlanError> {
        if instrument_id.is_empty()
            || !bid_price.is_finite()
            || !ask_price.is_finite()
            || bid_price <= 0.0
            || ask_price <= bid_price
        {
            return Err(QuotePlanError::InvalidInput(
                "SIM quote fields must be non-empty, finite, positive, and bid < ask".to_string(),
            ));
        }
        if instrument_id.len() > 4096
            || (!self.trackers.contains_key(instrument_id) && self.trackers.len() >= 256)
        {
            self.fail_closed = true;
            self.history_capacity_rejections += 1;
            return Err(QuotePlanError::InvalidInput(
                "SIM_HISTORY_CAPACITY: instrument observation rejected; fail closed".to_string(),
            ));
        }
        let midpoint = bid_price / 2.0 + ask_price / 2.0;
        let quoted_spread = ask_price - bid_price;
        // Exchange millisecond timestamps are not sequence numbers. Preserve
        // arrival order within a timestamp; never invent nanoseconds. Classify
        // stale/repeated observations before touching the SIM resolver or counts.
        let status = match self.latest_quotes.get(instrument_id) {
            Some(quote) if ts_event < quote.2 || (ts_event == quote.2 && !quote.0.is_finite()) => {
                self.quote_out_of_order_rejections += 1;
                "rejected_out_of_order"
            }
            Some(quote) if ts_event == quote.2 && bid_price == quote.3 && ask_price == quote.4 => {
                self.quote_duplicate_noops += 1;
                "duplicate_noop"
            }
            _ => "accepted",
        };
        if status == "accepted" {
            self.latest_quotes.insert(
                instrument_id.to_string(),
                (midpoint, quoted_spread, ts_event, bid_price, ask_price),
            );
            self.quote_updates += 1;
            self.trackers
                .entry(instrument_id.to_string())
                .or_insert_with(MicrostructureTracker::new)
                .resolve_markouts(ts_event, midpoint);
        }
        Ok(SimQuoteObservation {
            instrument_id: instrument_id.to_string(),
            bid_price,
            ask_price,
            midpoint,
            quoted_spread,
            ts_event,
            status,
            metrics: self.metrics_for(Some(instrument_id)),
            metrics_v2: self.metrics_v2_for(Some(instrument_id)),
        })
    }

    #[allow(clippy::too_many_arguments)]
    pub fn on_fill(
        &mut self,
        instrument_id: &str,
        last_px: f64,
        last_qty: f64,
        order_side: &str,
        commission: Option<&str>,
        ts_event: u64,
        role: &str,
    ) -> Result<SimFillObservation, QuotePlanError> {
        self.on_fill_context(
            instrument_id,
            last_px,
            last_qty,
            order_side,
            commission,
            ts_event,
            role,
            metrics_engine::microstructure::SignalContext::default(),
        )
    }

    /// Canonical NT caller supplies the decision/order link directly, not via a
    /// bridge-side order registry. Call this OR on_fill once per applied event.
    #[allow(clippy::too_many_arguments)]
    pub fn on_fill_with_signal(
        &mut self,
        instrument_id: &str,
        last_px: f64,
        last_qty: f64,
        order_side: &str,
        commission: Option<&str>,
        ts_event: u64,
        role: &str,
        client_order_id: &str,
        decision_id: &str,
        feature_epoch: u64,
        features: &[f64],
    ) -> Result<SimFillObservation, QuotePlanError> {
        if client_order_id.is_empty() || decision_id.is_empty() || features.is_empty() {
            return Err(QuotePlanError::InvalidInput(
                "SIM missing fill feature identity".to_string(),
            ));
        }
        self.on_fill_context(
            instrument_id,
            last_px,
            last_qty,
            order_side,
            commission,
            ts_event,
            role,
            metrics_engine::microstructure::SignalContext {
                decision_id: decision_id.to_string(),
                feature_epoch,
                client_order_id: Some(client_order_id.to_string()),
                features: features.to_vec(),
            },
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn on_fill_context(
        &mut self,
        instrument_id: &str,
        last_px: f64,
        last_qty: f64,
        order_side: &str,
        commission: Option<&str>,
        ts_event: u64,
        role: &str,
        context: metrics_engine::microstructure::SignalContext,
    ) -> Result<SimFillObservation, QuotePlanError> {
        if !matches!(role, "MAKER_ENTRY" | "MAKER_CLOSE" | "FLATTEN") {
            return Err(QuotePlanError::InvalidInput(
                "SIM fill role must be MAKER_ENTRY, MAKER_CLOSE or FLATTEN".to_string(),
            ));
        }
        if !last_px.is_finite() || !last_qty.is_finite() || last_px <= 0.0 || last_qty <= 0.0 {
            return Err(QuotePlanError::InvalidInput(
                "SIM fill price and quantity must be finite and positive".to_string(),
            ));
        }
        let side = match order_side {
            "BUY" => Side::Bid,
            "SELL" => Side::Ask,
            _ => {
                return Err(QuotePlanError::InvalidInput(
                    "SIM fill order_side must be BUY or SELL".to_string(),
                ));
            }
        };
        if self.fail_closed || commission.is_some_and(|value| value.len() > 4096) {
            self.fail_closed = true;
            self.history_capacity_rejections += 1;
            return Err(QuotePlanError::InvalidInput("SIM_HISTORY_CAPACITY: observation rejected; fail closed; preserve native event externally".to_string()));
        }
        let (quote_midpoint, quoted_spread, quote_ts, _, _) =
            self.latest_quotes.get(instrument_id).ok_or_else(|| {
                QuotePlanError::InvalidInput(
                    "SIM fill requires a prior QuoteTick for the instrument".to_string(),
                )
            })?;
        if !quote_midpoint.is_finite() || *quote_ts > ts_event {
            return Err(QuotePlanError::InvalidInput(
                "SIM fill cannot use future quote".to_string(),
            ));
        }
        let native_role = match role {
            "MAKER_ENTRY" => "MAKER_ENTRY",
            "MAKER_CLOSE" => "MAKER_CLOSE",
            "FLATTEN" => "FLATTEN",
            _ => unreachable!(),
        };
        // Existing instrument capacity also bounds diagnostic volume storage.
        let (quantity, notional) = self
            .nt_fill_volume
            .get(instrument_id)
            .copied()
            .unwrap_or_default();
        let next_volume = (quantity + last_qty, notional + last_px * last_qty);
        if !next_volume.0.is_finite() || !next_volume.1.is_finite() {
            return Err(QuotePlanError::InvalidInput(
                "SIM diagnostic volume overflow".into(),
            ));
        }
        let result = self
            .trackers
            .get_mut(instrument_id)
            .expect("prior quote owns tracker")
            .on_fill_with_signal(
                ts_event,
                last_px,
                last_qty,
                side,
                *quote_midpoint,
                *quoted_spread,
                native_role,
                context,
            );
        // Copy quote values before mapping errors through the mutable bridge.
        let quote_midpoint = *quote_midpoint;
        self.map_signal_result(result)?;
        self.fill_updates += 1;
        self.nt_fill_volume
            .insert(instrument_id.to_owned(), next_volume);
        let execution_deviation = last_px - quote_midpoint;
        match role {
            "MAKER_ENTRY" => self
                .nt_derived_maker_entry_execution_deviation
                .push(execution_deviation),
            "MAKER_CLOSE" => self
                .nt_derived_maker_close_execution_deviation
                .push(execution_deviation),
            "FLATTEN" => self
                .nt_derived_flatten_execution_deviation
                .push(execution_deviation),
            _ => unreachable!(),
        }
        if let Some(commission) = commission {
            self.nt_commission_totals.observe(commission);
            push_recent(&mut self.nt_commission_events, commission.to_string());
        }
        let observation = SimFillObservation {
            instrument_id: instrument_id.to_string(),
            last_px,
            last_qty,
            order_side: order_side.to_string(),
            nt_commission: commission.map(str::to_string),
            ts_event,
            role: role.to_string(),
            quote_midpoint,
            // This is an NT raw-field-derived observation, not a SIM semantic owner.
            nt_derived_execution_deviation: Some(execution_deviation),
        };
        push_recent(&mut self.nt_fill_history, observation.clone());
        Ok(observation)
    }

    pub fn on_position_closed(&mut self, realized_pnl: Option<&str>) -> Result<(), QuotePlanError> {
        if let Some(realized_pnl) = realized_pnl {
            if realized_pnl.is_empty() {
                return Err(QuotePlanError::InvalidInput(
                    "NT realized_pnl must not be empty".to_string(),
                ));
            }
            if self.fail_closed || realized_pnl.len() > 4096 {
                self.fail_closed = true;
                self.history_capacity_rejections += 1;
                return Err(QuotePlanError::InvalidInput("SIM_HISTORY_CAPACITY: observation rejected; fail closed; preserve native event externally".to_string()));
            }
            self.nt_realized_pnl_totals.observe(realized_pnl);
            push_recent(&mut self.nt_realized_pnl_events, realized_pnl.to_string());
        }
        Ok(())
    }

    #[must_use]
    pub fn snapshot(&self) -> SimAttributionSnapshot {
        self.snapshot_with_history(true)
    }

    /// Same schema without cloning raw windows; for per-event scalar wires.
    #[must_use]
    pub fn snapshot_summary(&self) -> SimAttributionSnapshot {
        self.snapshot_with_history(false)
    }

    fn snapshot_with_history(&self, include_history: bool) -> SimAttributionSnapshot {
        let mut volume: Vec<_> = self
            .nt_fill_volume
            .iter()
            .map(|(id, &(quantity, notional))| (id.clone(), quantity, notional))
            .collect();
        volume.sort_by(|a, b| a.0.cmp(&b.0));
        SimAttributionSnapshot {
            fail_closed: self.fail_closed,
            history_capacity_rejections: self.history_capacity_rejections,
            quote_updates: self.quote_updates,
            quote_duplicate_noops: self.quote_duplicate_noops,
            quote_out_of_order_rejections: self.quote_out_of_order_rejections,
            fill_updates: self.fill_updates,
            metrics: self.metrics(),
            metrics_v2: self.metrics_v2(),
            nt_derived_maker_entry_execution_deviation: self
                .nt_derived_maker_entry_execution_deviation
                .average(),
            nt_derived_maker_close_execution_deviation: self
                .nt_derived_maker_close_execution_deviation
                .average(),
            nt_derived_flatten_execution_deviation: self
                .nt_derived_flatten_execution_deviation
                .average(),
            nt_derived_maker_entry_execution_deviation_samples: self
                .nt_derived_maker_entry_execution_deviation
                .count,
            nt_derived_maker_close_execution_deviation_samples: self
                .nt_derived_maker_close_execution_deviation
                .count,
            nt_derived_flatten_execution_deviation_samples: self
                .nt_derived_flatten_execution_deviation
                .count,
            nt_commission_events: if include_history {
                self.nt_commission_events.iter().cloned().collect()
            } else {
                Vec::new()
            },
            nt_realized_pnl: self.nt_realized_pnl_events.back().cloned(),
            nt_realized_pnl_events: if include_history {
                self.nt_realized_pnl_events.iter().cloned().collect()
            } else {
                Vec::new()
            },
            nt_fill_history: if include_history {
                self.nt_fill_history.iter().cloned().collect()
            } else {
                Vec::new()
            },
            nt_lifetime_commission_events: self.nt_commission_totals.events,
            nt_commission_event_count: self.nt_commission_totals.events,
            nt_commission_retained_count: self.nt_commission_events.len() as u64,
            nt_fill_retained_count: self.nt_fill_history.len() as u64,
            nt_realized_pnl_event_count: self.nt_realized_pnl_totals.events,
            nt_realized_pnl_retained_count: self.nt_realized_pnl_events.len() as u64,
            nt_lifetime_realized_pnl_events: self.nt_realized_pnl_totals.events,
            nt_lifetime_commission_totals: self.nt_commission_totals.totals(),
            nt_lifetime_realized_pnl_totals: self.nt_realized_pnl_totals.totals(),
            nt_lifetime_commission_unaggregated: self.nt_commission_totals.unaggregated,
            nt_lifetime_realized_pnl_unaggregated: self.nt_realized_pnl_totals.unaggregated,
            nt_lifetime_fill_volume: volume,
            native_owner:
                "microstructure-sim::metrics-engine; NT_RAW_FIELDS; NT_DERIVED_OBSERVATION",
        }
    }

    /// Records features visible at observed_ts. H is explicit event-time ns.
    /// The caller certifies quote freshness/epoch; no quote cache is added here.
    pub fn observe_market_signal(
        &mut self,
        instrument_id: &str,
        decision_id: &str,
        feature_epoch: u64,
        observed_ts: u64,
        features: &[f64],
        horizon_ns: u64,
    ) -> Result<(), QuotePlanError> {
        if self.fail_closed {
            self.history_capacity_rejections += 1;
            return Err(QuotePlanError::InvalidInput(
                "SIM_HISTORY_CAPACITY: fail closed".to_string(),
            ));
        }
        let &(midpoint, _, quote_ts, _, _) =
            self.latest_quotes.get(instrument_id).ok_or_else(|| {
                QuotePlanError::InvalidInput(
                    "SIM market signal requires a prior QuoteTick".to_string(),
                )
            })?;
        if !midpoint.is_finite() || quote_ts > observed_ts {
            return Err(QuotePlanError::InvalidInput(
                "SIM feature cannot use future quote".to_string(),
            ));
        }
        let result = self
            .trackers
            .get_mut(instrument_id)
            .expect("prior quote owns tracker")
            .observe_market_signal(
                observed_ts,
                midpoint,
                horizon_ns,
                metrics_engine::microstructure::SignalContext {
                    decision_id: decision_id.to_string(),
                    feature_epoch,
                    client_order_id: None,
                    features: features.to_vec(),
                },
            );
        self.map_signal_result(result)
    }

    fn map_signal_result(
        &mut self,
        result: Result<(), metrics_engine::microstructure::SignalObservationError>,
    ) -> Result<(), QuotePlanError> {
        result.map_err(|error| {
            if error == metrics_engine::microstructure::SignalObservationError::Capacity {
                self.fail_closed = true;
                self.history_capacity_rejections += 1;
            }
            QuotePlanError::InvalidInput(format!("SIM signal observation rejected: {error:?}"))
        })
    }

    /// Timer entry point. None/invalid mid marks due labels unavailable forever.
    /// Both this and on_quote leave all labels in the SIM-owned bounded output.
    /// Read-only original SIM producer; no window or markout math in LATTICE.
    pub fn toxicity_signal(
        &self,
        instrument_id: &str,
        now_ns: u64,
    ) -> Option<metrics_engine::RollingMicrostructureSignal> {
        self.trackers
            .get(instrument_id)
            .map(|tracker| tracker.rolling_signal(now_ns))
    }

    pub fn resolve_markouts(
        &mut self,
        instrument_id: &str,
        ts_event: u64,
        current_mid: Option<f64>,
    ) -> Result<(), QuotePlanError> {
        let tracker = self
            .trackers
            .get_mut(instrument_id)
            .ok_or_else(|| QuotePlanError::InvalidInput("SIM unknown instrument".to_string()))?;
        tracker.resolve_markouts(ts_event, current_mid.unwrap_or(f64::NAN));
        Ok(())
    }

    /// Consume after on_quote or resolve_markouts; draining twice yields no duplicates.
    /// Market and fill targets share this interface but retain distinct role labels.
    pub fn drain_matured_labels(
        &mut self,
        instrument_id: &str,
    ) -> Result<Vec<SimMarketSignalLabel>, QuotePlanError> {
        let tracker = self
            .trackers
            .get_mut(instrument_id)
            .ok_or_else(|| QuotePlanError::InvalidInput("SIM unknown instrument".to_string()))?;
        Ok(tracker
            .drain_matured_labels()
            .into_iter()
            .map(|label| SimMarketSignalLabel {
                instrument_id: instrument_id.to_string(),
                decision_id: label.context.decision_id,
                feature_epoch: label.context.feature_epoch,
                client_order_id: label.context.client_order_id,
                observed_ts: label.observed_ts,
                matured_ts: label.matured_ts,
                horizon_ns: label.horizon_ns,
                features: label.context.features,
                label: label.label,
                label_role: label.label_role,
                // A label is evidence, never a claim that a model has been calibrated.
                execution_calibrated: false,
            })
            .collect())
    }

    fn metrics_v2(&self) -> SimAttributionMetricsV2 {
        self.metrics_v2_for(None)
    }

    fn metrics_v2_for(&self, instrument_id: Option<&str>) -> SimAttributionMetricsV2 {
        let mut result = SimAttributionMetricsV2 {
            markout_values: [None; 4],
            markout_sample_counts: [0; 4],
            markout_unavailable_counts: [0; 4],
            markout_capacity_rejections: 0,
        };
        let mut sums = [0.0; 4];
        for (id, tracker) in &self.trackers {
            if instrument_id.is_some_and(|requested| requested != id) {
                continue;
            }
            let metrics = tracker.snapshot();
            for i in 0..4 {
                sums[i] += metrics.markout_values[i].unwrap_or(0.0)
                    * metrics.markout_sample_counts[i] as f64;
                result.markout_sample_counts[i] += metrics.markout_sample_counts[i];
                result.markout_unavailable_counts[i] += metrics.markout_unavailable_counts[i];
            }
            result.markout_capacity_rejections += metrics.markout_capacity_rejections;
        }
        result.markout_values = std::array::from_fn(|i| {
            (result.markout_sample_counts[i] > 0)
                .then(|| sums[i] / result.markout_sample_counts[i] as f64)
        });
        result
    }

    fn metrics(&self) -> SimAttributionMetrics {
        self.metrics_for(None)
    }

    fn metrics_for(&self, instrument_id: Option<&str>) -> SimAttributionMetrics {
        let mut sums = [0.0; 4];
        let mut counts = [0; 4];
        let mut spread_capture = 0.0;
        let mut adverse_selection = 0.0;
        for (id, tracker) in &self.trackers {
            if instrument_id.is_some_and(|requested| requested != id) {
                continue;
            }
            let metrics = tracker.snapshot();
            for i in 0..4 {
                sums[i] += metrics.markout_values[i].unwrap_or(0.0)
                    * metrics.markout_sample_counts[i] as f64;
                counts[i] += metrics.markout_sample_counts[i];
            }
            spread_capture += metrics.pnl_spread_capture;
            adverse_selection += metrics.pnl_adverse_selection;
        }
        let values: [f64; 4] = std::array::from_fn(|i| {
            if counts[i] == 0 {
                0.0
            } else {
                sums[i] / counts[i] as f64
            }
        });
        SimAttributionMetrics {
            markout_1s: values[0],
            markout_5s: values[1],
            markout_30s: values[2],
            markout_5min: values[3],
            spread_capture,
            adverse_selection,
        }
    }
}

const SIM_RECENT_HISTORY: usize = 5_000;

/// Fixed-budget diagnostic NT fact reduction, never authoritative account state.
#[derive(Default)]
struct LifetimeMoney {
    events: u64,
    unaggregated: u64,
    by_currency: HashMap<String, market_maker_rs::Decimal>,
}

impl LifetimeMoney {
    fn observe(&mut self, raw: &str) {
        self.events += 1;
        let parsed = (|| {
            let mut words = raw.split_whitespace();
            let amount = words.next()?;
            let currency = words.next()?;
            if words.next().is_some()
                || currency.len() > 64
                || !currency.bytes().all(|b| b.is_ascii_alphanumeric())
            {
                return None;
            }
            // NT Money can contain grouping separators. Validate before removal.
            if amount.contains(',') {
                let unsigned = amount.trim_start_matches(['-', '+']);
                let integer = unsigned.split('.').next()?;
                let groups: Vec<_> = integer.split(',').collect();
                if groups[0].is_empty()
                    || groups[0].len() > 3
                    || !groups[0].bytes().all(|b| b.is_ascii_digit())
                    || groups[1..]
                        .iter()
                        .any(|g| g.len() != 3 || !g.bytes().all(|b| b.is_ascii_digit()))
                    || unsigned.split('.').skip(1).any(|part| part.contains(','))
                {
                    return None;
                }
            }
            let amount = amount
                .replace(',', "")
                .parse::<market_maker_rs::Decimal>()
                .ok()?;
            if !self.by_currency.contains_key(currency) && self.by_currency.len() >= 256 {
                return None;
            }
            let previous = self.by_currency.get(currency).copied().unwrap_or_default();
            let total = previous.checked_add(amount)?;
            self.by_currency.insert(currency.to_owned(), total);
            Some(())
        })();
        if parsed.is_none() {
            self.unaggregated += 1;
        }
    }

    fn totals(&self) -> Vec<String> {
        let mut values: Vec<_> = self.by_currency.iter().collect();
        values.sort_by(|a, b| a.0.cmp(b.0));
        values
            .into_iter()
            .map(|(currency, total)| format!("{} {currency}", total.normalize()))
            .collect()
    }
}

fn push_recent<T>(history: &mut VecDeque<T>, value: T) {
    if history.len() == SIM_RECENT_HISTORY {
        history.pop_front();
    }
    history.push_back(value);
}

#[derive(Default)]
struct LifetimeMean {
    sum: f64,
    count: u64,
}

impl LifetimeMean {
    fn push(&mut self, value: f64) {
        self.sum += value;
        self.count += 1;
    }

    fn average(&self) -> Option<f64> {
        (self.count > 0).then(|| self.sum / self.count as f64)
    }
}

impl Default for SimAttributionBridge {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod quote_order_tests {
    use super::*;

    #[test]
    fn equal_exchange_time_is_valid_and_repeat_is_idempotent() {
        let mut owner = SimAttributionBridge::new();
        owner.on_quote("BTC", 99.0, 101.0, 1_000_000).unwrap();
        let quote = owner.on_quote("BTC", 100.0, 102.0, 1_000_000).unwrap();
        assert_eq!(quote.status, "accepted");
        assert_eq!(quote.midpoint, 101.0);
        assert_eq!(owner.snapshot().quote_updates, 2);
        assert_eq!(
            owner
                .on_quote("BTC", 100.0, 102.0, 1_000_000)
                .unwrap()
                .status,
            "duplicate_noop"
        );
        assert_eq!(
            owner.on_quote("BTC", 98.0, 100.0, 999_999).unwrap().status,
            "rejected_out_of_order"
        );
        let snapshot = owner.snapshot();
        assert_eq!(snapshot.quote_updates, 2);
        assert_eq!(snapshot.quote_duplicate_noops, 1);
        assert_eq!(snapshot.quote_out_of_order_rejections, 1);
        assert_eq!(owner.latest_quotes["BTC"].0, 101.0);
        assert!(owner.check_quote_order("BTC", 999_999).is_err());
        assert!(owner.check_quote_order("BTC", 1_000_000).is_ok());
    }
}
