//! Thin Python transport for the original MMRS synchronized correlation owner.
//! Timestamps are milliseconds; caller owns ns conversion and epoch boundaries.

use market_maker_rs::risk::{AssetId, CorrelationObservationSnapshot, CorrelationObservations};
use market_maker_rs::Decimal;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

fn error(e: impl std::fmt::Display) -> PyErr {
    PyValueError::new_err(e.to_string())
}

#[pyclass(name = "NettingCorrelations")]
pub struct PyNettingCorrelations {
    owner: CorrelationObservations,
}

#[pymethods]
impl PyNettingCorrelations {
    #[new]
    fn new(names: Vec<String>) -> PyResult<Self> {
        Ok(Self {
            owner: CorrelationObservations::new(names.into_iter().map(AssetId::from).collect())
                .map_err(error)?,
        })
    }

    /// Every universe epoch resets even retained names. No second universe state.
    fn reset(&mut self, names: Vec<String>) -> PyResult<()> {
        self.owner
            .reset(names.into_iter().map(AssetId::from).collect())
            .map_err(error)
    }

    /// First true quote per second wins; no generated samples or fill fallback.
    fn observe(&mut self, symbol: &str, price: &str, ts_ms: u64) -> PyResult<bool> {
        self.owner
            .observe(
                &AssetId::new(symbol),
                price.parse::<Decimal>().map_err(error)?,
                ts_ms,
            )
            .map_err(error)
    }

    /// Returns only an original-MMRS checked/PSD snapshot, otherwise ValueError.
    fn snapshot<'py>(
        &self,
        py: Python<'py>,
        now_ms: u64,
        max_age_ms: u64,
    ) -> PyResult<Bound<'py, PyDict>> {
        let snapshot = self.owner.snapshot(now_ms, max_age_ms).map_err(error)?;
        snapshot_dict(py, snapshot)
    }

    /// Recompute from the real synchronized observations in the requested scope.
    fn snapshot_for_assets<'py>(
        &self,
        py: Python<'py>,
        names: Vec<String>,
        now_ms: u64,
        max_age_ms: u64,
    ) -> PyResult<Bound<'py, PyDict>> {
        let assets: Vec<AssetId> = names.into_iter().map(AssetId::from).collect();
        let snapshot = self
            .owner
            .snapshot_for_assets(&assets, now_ms, max_age_ms)
            .map_err(error)?;
        snapshot_dict(py, snapshot)
    }
}

fn snapshot_dict<'py>(
    py: Python<'py>,
    snapshot: CorrelationObservationSnapshot,
) -> PyResult<Bound<'py, PyDict>> {
    let matrix = &snapshot.matrix;
    let assets = matrix.assets();
    let rows: Vec<Vec<String>> = assets
        .iter()
        .map(|a| {
            assets
                .iter()
                .map(|b| {
                    matrix
                        .get_correlation(a, b)
                        .map(|value| value.to_string())
                        .ok_or_else(|| error("Missing native correlation entry"))
                })
                .collect::<PyResult<Vec<_>>>()
        })
        .collect::<PyResult<Vec<_>>>()?;
    let result = PyDict::new(py);
    result.set_item(
        "names",
        assets.iter().map(|a| a.as_str()).collect::<Vec<_>>(),
    )?;
    result.set_item("rows", rows)?;
    result.set_item("sample_count", snapshot.sample_count)?;
    result.set_item("timestamp_ms", matrix.last_update())?;
    result.set_item("checked", true)?;
    result.set_item("source", "MMRS_SYNCHRONIZED_LOG_RETURN_REAL_1S_BUCKETS")?;
    Ok(result)
}
