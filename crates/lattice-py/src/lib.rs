//! NETTING-only thin native exports. RuntimeUniverse is preserved verbatim.
use lattice_runtime::{AdmissionBlockReason, RuntimeUniverse};
use pyo3::prelude::*;
use pyo3::types::PyDict;
mod netting_correlation;
mod netting_model;
mod netting_policy;
mod netting_sim;
#[pyclass(name = "RuntimeUniverse")]
struct PyRuntimeUniverse {
    inner: RuntimeUniverse,
}

#[pymethods]
impl PyRuntimeUniverse {
    #[new]
    fn new(symbols: Vec<String>) -> PyResult<Self> {
        if symbols.is_empty() || symbols.iter().any(|s| s.is_empty()) {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "explicit preload symbols required",
            ));
        }
        let mut inner = RuntimeUniverse::new();
        for symbol in symbols {
            inner.add(&symbol).map_err(Self::blocked)?;
        }
        Ok(Self { inner })
    }

    fn pause(&mut self, symbol: &str) -> PyResult<()> {
        self.inner.pause(symbol).map_err(Self::blocked)
    }

    fn add_cold(&mut self, symbol: &str) -> PyResult<u64> {
        self.inner.add_cold(symbol).map_err(Self::blocked)
    }

    fn set_warming(&mut self, symbol: &str) -> PyResult<()> {
        self.inner.set_warming(symbol).map_err(Self::blocked)
    }

    fn activate(&mut self, symbol: &str, ready: bool) -> PyResult<()> {
        self.inner.activate(symbol, ready).map_err(Self::blocked)
    }

    fn recover(&mut self, symbol: &str) -> PyResult<()> {
        self.inner.recover(symbol).map_err(Self::blocked)
    }

    fn begin_drain(&mut self, symbol: &str) -> PyResult<()> {
        self.inner.begin_drain(symbol).map_err(Self::blocked)
    }

    fn remove_observed(
        &mut self,
        symbol: &str,
        owned_orders: usize,
        nonzero_positions: usize,
    ) -> PyResult<()> {
        self.inner
            .remove_observed(symbol, owned_orders, nonzero_positions)
            .map_err(Self::blocked)
    }

    fn resume(
        &mut self,
        symbol: &str,
        metadata_valid: bool,
        reconciliation_clean: bool,
    ) -> PyResult<()> {
        self.inner
            .resume(symbol, metadata_valid, reconciliation_clean)
            .map_err(Self::blocked)
    }

    fn permit(&self, symbol: &str) -> PyResult<String> {
        self.inner
            .permit(symbol)
            .map(|p| format!("{p:?}"))
            .map_err(Self::blocked)
    }

    fn admitted(&self, symbol: &str) -> bool {
        self.inner.admit(symbol, false).is_ok()
    }

    fn admitted_inactive_passive_reduce_only(
        &self,
        symbol: &str,
        member_epoch: u64,
        passive: bool,
        reduce_only: bool,
    ) -> bool {
        self.inner
            .admit_inactive_passive_reduce_only(symbol, member_epoch, passive, reduce_only)
            .is_ok()
    }

    fn active_symbols(&self) -> Vec<String> {
        self.inner.active_symbols()
    }

    fn member_state(&self, symbol: &str) -> PyResult<String> {
        self.inner
            .member(symbol)
            .map(|member| format!("{:?}", member.state))
            .map_err(Self::blocked)
    }

    fn member_epoch(&self, symbol: &str) -> PyResult<u64> {
        self.inner
            .member(symbol)
            .map(|member| member.member_epoch)
            .map_err(Self::blocked)
    }

    fn snapshot(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let snapshot = self.inner.snapshot();
        let dict = PyDict::new(py);
        dict.set_item("schema_version", snapshot.schema_version)?;
        dict.set_item("universe_version", snapshot.universe_version)?;
        let members: Vec<_> = snapshot
            .members
            .into_iter()
            .map(|(symbol, member)| {
                (
                    symbol,
                    format!("{:?}", member.state),
                    member.member_epoch,
                    member.universe_version,
                )
            })
            .collect();
        dict.set_item("members", members)?;
        Ok(dict.into())
    }

    /// Creates a fresh Rust owner; no Python membership owner is reconstructed.
    #[staticmethod]
    fn from_snapshot(snapshot: &Bound<'_, PyDict>) -> PyResult<Self> {
        let mut owner = Self {
            inner: RuntimeUniverse::new(),
        };
        owner.restore(snapshot)?;
        Ok(owner)
    }

    fn restore(&mut self, snapshot: &Bound<'_, PyDict>) -> PyResult<()> {
        let required = |key: &str| -> PyResult<Bound<'_, PyAny>> {
            snapshot.get_item(key)?.ok_or_else(|| {
                pyo3::exceptions::PyValueError::new_err(format!("missing snapshot field: {key}"))
            })
        };
        let schema_version = required("schema_version")?.extract::<u32>()?;
        let universe_version = required("universe_version")?.extract::<u64>()?;
        let rows = required("members")?.extract::<Vec<(String, String, u64, u64)>>()?;
        let mut members = Vec::with_capacity(rows.len());
        for (symbol, state, member_epoch, universe_version) in rows {
            use lattice_runtime::RuntimeMemberState;
            let state = match state.as_str() {
                "Cold" => RuntimeMemberState::Cold,
                "Warming" => RuntimeMemberState::Warming,
                "Active" => RuntimeMemberState::Active,
                "Paused" => RuntimeMemberState::Paused,
                "Draining" => RuntimeMemberState::Draining,
                "Recovery" => RuntimeMemberState::Recovery,
                "Removed" => RuntimeMemberState::Removed,
                _ => {
                    return Err(pyo3::exceptions::PyValueError::new_err(
                        "invalid member state",
                    ));
                }
            };
            members.push((
                symbol,
                lattice_runtime::RuntimeMember {
                    state,
                    member_epoch,
                    universe_version,
                },
            ));
        }
        self.inner
            .restore(lattice_runtime::RuntimeUniverseSnapshot {
                schema_version,
                universe_version,
                members,
            })
            .map_err(Self::blocked)
    }

    fn universe_version(&self) -> u64 {
        self.inner.universe_version()
    }
}

impl PyRuntimeUniverse {
    fn blocked(reason: AdmissionBlockReason) -> PyErr {
        pyo3::exceptions::PyValueError::new_err(format!("control blocked: {reason:?}"))
    }
}

#[pymodule]
fn lattice_py(_py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<PyRuntimeUniverse>()?;
    module.add_class::<netting_model::PyNettingModel>()?;
    module.add_class::<netting_correlation::PyNettingCorrelations>()?;
    netting_sim::register(module)?;
    module.add_function(wrap_pyfunction!(netting_policy::netting_quantity, module)?)?;
    module.add_function(wrap_pyfunction!(
        netting_policy::netting_allocations,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        netting_policy::netting_portfolio_risk,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        netting_policy::netting_check_order,
        module
    )?)?;
    module.add_function(wrap_pyfunction!(
        netting_policy::netting_reduce_capacity,
        module
    )?)?;
    Ok(())
}
