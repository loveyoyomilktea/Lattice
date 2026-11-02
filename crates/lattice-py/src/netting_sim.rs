//! Read-only attribution boundary. NT remains the execution/accounting owner.
//! Exact raw observations are a bounded diagnostic window, not an execution ledger.
//! Duplicate protection covers only the retained 5,000 observations. After eviction,
//! ancient duplicates are not guaranteed rejected; unique NT callbacks remain the
//! original execution/accounting owner's responsibility.
use lattice_adapter::SimAttributionBridge;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use std::collections::VecDeque;

const RECENT_OBSERVATIONS: usize = 5_000;

struct NtRawObservation {
    instrument_id: String,
    trade_id: String,
    last_px: String,
    last_qty: String,
    order_side: String,
    commission: Option<String>,
    currency: Option<String>,
    ts_event: u64,
    role: String,
    liquidity_side: Option<String>,
}

impl NtRawObservation {
    fn to_python(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let dict = PyDict::new(py);
        dict.set_item("source", "NT")?;
        dict.set_item("instrument_id", &self.instrument_id)?;
        dict.set_item("trade_id", &self.trade_id)?;
        dict.set_item("last_px", &self.last_px)?;
        dict.set_item("last_qty", &self.last_qty)?;
        dict.set_item("order_side", &self.order_side)?;
        dict.set_item("commission", &self.commission)?;
        dict.set_item("currency", &self.currency)?;
        dict.set_item("ts_event", self.ts_event)?;
        dict.set_item("role", &self.role)?;
        dict.set_item("liquidity_side", &self.liquidity_side)?;
        Ok(dict.into())
    }
}

#[pyclass]
pub struct NettingAttribution {
    inner: SimAttributionBridge,
    nt_raw: VecDeque<NtRawObservation>,
}

#[pymethods]
impl NettingAttribution {
    #[new]
    fn new() -> Self {
        Self {
            inner: SimAttributionBridge::new(),
            nt_raw: VecDeque::with_capacity(RECENT_OBSERVATIONS),
        }
    }

    fn on_quote(
        &mut self,
        py: Python<'_>,
        instrument_id: &str,
        bid_price: f64,
        ask_price: f64,
        ts_event: u64,
    ) -> PyResult<Py<PyAny>> {
        let quote = self
            .inner
            .on_quote(instrument_id, bid_price, ask_price, ts_event)
            .map_err(|error| PyValueError::new_err(format!("SIM quote blocked: {error:?}")))?;
        let dict = PyDict::new(py);
        dict.set_item("source", "NT_QUOTE")?;
        dict.set_item("status", quote.status)?;
        dict.set_item("instrument_id", quote.instrument_id)?;
        dict.set_item("bid_price", quote.bid_price)?;
        dict.set_item("ask_price", quote.ask_price)?;
        dict.set_item("midpoint", quote.midpoint)?;
        dict.set_item("quoted_spread", quote.quoted_spread)?;
        dict.set_item("ts_event", quote.ts_event)?;
        Ok(dict.into())
    }

    /// Price/quantity/commission strings are retained verbatim; float projections
    /// are used only by the existing SIM tracker. The caller supplies applied NT
    /// events once; this observer neither authenticates nor applies executions.
    /// Raw liquidity_side is an NT fact, independent of the semantic SIM role.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (instrument_id, trade_id, last_px, last_qty, order_side, commission, currency, ts_event, role, liquidity_side=None))]
    fn on_fill(
        &mut self,
        py: Python<'_>,
        instrument_id: String,
        trade_id: String,
        last_px: String,
        last_qty: String,
        order_side: String,
        commission: Option<String>,
        currency: Option<String>,
        ts_event: u64,
        role: String,
        liquidity_side: Option<String>,
    ) -> PyResult<Py<PyAny>> {
        for value in [
            &instrument_id,
            &trade_id,
            &last_px,
            &last_qty,
            &order_side,
            &role,
        ] {
            if value.is_empty() || value.len() > 4096 {
                return Err(PyValueError::new_err(
                    "NT raw identity/field length invalid",
                ));
            }
        }
        if commission.is_some() != currency.is_some()
            || commission
                .as_ref()
                .is_some_and(|v| v.is_empty() || v.len() > 2048)
            || currency
                .as_ref()
                .is_some_and(|v| v.is_empty() || v.len() > 64)
        {
            return Err(PyValueError::new_err(
                "NT commission and currency must be supplied together within bounds",
            ));
        }
        if !matches!(
            liquidity_side.as_deref(),
            None | Some("MAKER" | "TAKER" | "NO_LIQUIDITY_SIDE")
        ) {
            return Err(PyValueError::new_err(
                "NT liquidity_side must be MAKER, TAKER, or NO_LIQUIDITY_SIDE",
            ));
        }
        // Reuse the bounded diagnostic window, not a second identity ledger.
        // Reject before attribution mutation: even changed payloads with the same
        // NT instrument/trade identity are duplicate events, not new samples.
        if self.nt_raw.iter().any(|observation| {
            observation.instrument_id == instrument_id && observation.trade_id == trade_id
        }) {
            return Err(PyValueError::new_err("duplicate NT fill identity"));
        }
        let price = last_px
            .parse::<f64>()
            .map_err(|_| PyValueError::new_err("NT last_px must project to a SIM number"))?;
        let quantity = last_qty
            .parse::<f64>()
            .map_err(|_| PyValueError::new_err("NT last_qty must project to a SIM number"))?;
        // Existing bridge accepts NT Money text; do not aggregate or convert here.
        let money = commission
            .as_ref()
            .zip(currency.as_ref())
            .map(|(amount, code)| format!("{amount} {code}"));
        self.inner
            .on_fill(
                &instrument_id,
                price,
                quantity,
                &order_side,
                money.as_deref(),
                ts_event,
                &role,
            )
            .map_err(|error| PyValueError::new_err(format!("SIM fill blocked: {error:?}")))?;
        let raw = NtRawObservation {
            instrument_id,
            trade_id,
            last_px,
            last_qty,
            order_side,
            commission,
            currency,
            ts_event,
            role,
            liquidity_side,
        };
        let result = raw.to_python(py)?;
        if self.nt_raw.len() == RECENT_OBSERVATIONS {
            self.nt_raw.pop_front();
        }
        self.nt_raw.push_back(raw);
        Ok(result)
    }

    fn toxicity_signal(
        &self,
        py: Python<'_>,
        instrument_id: &str,
        now_ns: u64,
    ) -> PyResult<Py<PyAny>> {
        let out = PyDict::new(py);
        out.set_item("owner", "SIM")?;
        if let Some(signal) = self.inner.toxicity_signal(instrument_id, now_ns) {
            out.set_item("markout_3s", signal.markout_3s)?;
            out.set_item("markout_10s", signal.markout_10s)?;
            out.set_item("markout_3s_valid_count", signal.markout_3s_valid_count)?;
            out.set_item("markout_10s_valid_count", signal.markout_10s_valid_count)?;
            out.set_item("toxicity_score", signal.toxicity_score)?;
            out.set_item("circuit_level", signal.circuit_level)?;
        } else {
            out.set_item("circuit_level", py.None())?;
            out.set_item("reason", "NO_SIM_TRACKER")?;
        }
        Ok(out.into_any().unbind())
    }

    #[pyo3(signature = (instrument_id, ts_event, current_mid=None))]
    fn resolve_markouts(
        &mut self,
        instrument_id: &str,
        ts_event: u64,
        current_mid: Option<f64>,
    ) -> PyResult<()> {
        self.inner
            .resolve_markouts(instrument_id, ts_event, current_mid)
            .map_err(|error| {
                PyValueError::new_err(format!("SIM markout resolution blocked: {error:?}"))
            })
    }

    #[pyo3(signature = (include_history=true))]
    fn snapshot(&self, py: Python<'_>, include_history: bool) -> PyResult<Py<PyAny>> {
        // No clone of the bridge's NT history, no second set of derived formulas.
        let snapshot = self.inner.snapshot_summary();
        let dict = PyDict::new(py);
        dict.set_item("quote_updates", snapshot.quote_updates)?;
        dict.set_item("quote_duplicate_noops", snapshot.quote_duplicate_noops)?;
        dict.set_item(
            "quote_out_of_order_rejections",
            snapshot.quote_out_of_order_rejections,
        )?;
        dict.set_item("fill_updates", snapshot.fill_updates)?;
        dict.set_item("attribution_fail_closed", snapshot.fail_closed)?;
        dict.set_item(
            "attribution_history_capacity_rejections",
            snapshot.history_capacity_rejections,
        )?;
        let sim = PyDict::new(py);
        sim.set_item("source", "SIM")?;
        sim.set_item("native_owner", snapshot.native_owner)?;
        sim.set_item("markout_1s", snapshot.metrics.markout_1s)?;
        sim.set_item("markout_5s", snapshot.metrics.markout_5s)?;
        sim.set_item("markout_30s", snapshot.metrics.markout_30s)?;
        sim.set_item("markout_5min", snapshot.metrics.markout_5min)?;
        sim.set_item("markout_values", snapshot.metrics_v2.markout_values)?;
        sim.set_item(
            "markout_sample_counts",
            snapshot.metrics_v2.markout_sample_counts,
        )?;
        sim.set_item(
            "markout_unavailable_counts",
            snapshot.metrics_v2.markout_unavailable_counts,
        )?;
        sim.set_item(
            "markout_capacity_rejections",
            snapshot.metrics_v2.markout_capacity_rejections,
        )?;
        sim.set_item("spread_capture", snapshot.metrics.spread_capture)?;
        sim.set_item("adverse_selection", snapshot.metrics.adverse_selection)?;
        dict.set_item("native_sim", sim)?;
        let raw = PyList::empty(py);
        if include_history {
            for observation in &self.nt_raw {
                raw.append(observation.to_python(py)?)?;
            }
        }
        dict.set_item("nt_raw", raw)?;
        Ok(dict.into())
    }
}

pub fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<NettingAttribution>()?;
    Ok(())
}
