use crate::economics::{calculate_net_edge, EconomicsInput};
use crate::risk::{check_projected_exposure, ExposureInput};
use crate::OrderPlan;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AdmissionError {
    NonMakerOrder,
    RiskRejected,
    EconomicsRejected,
}

pub fn admit_quote(
    order: &OrderPlan,
    exposure: &ExposureInput,
    economics: &EconomicsInput,
) -> Result<(), AdmissionError> {
    if !order.post_only || order.reduce_only {
        return Err(AdmissionError::NonMakerOrder);
    }
    check_projected_exposure(exposure).map_err(|_| AdmissionError::RiskRejected)?;
    calculate_net_edge(economics).map_err(|_| AdmissionError::EconomicsRejected)?;
    Ok(())
}
