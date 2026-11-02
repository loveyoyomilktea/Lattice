//! Authorized pure LATTICE quantity policy; no execution or position ledger.
//! Strong-side baseline is fixed; only a consistent reducing weak side is boosted.
use market_maker_rs::{risk::RiskLimits, Decimal};

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct NetPositionBase(pub Decimal);
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct MidPrice(pub Decimal);
#[derive(Debug, Clone)]
pub struct InventoryConfig {
    /// Quantity boost only, distinct from execution-intensity kappa.
    pub size_boost: Decimal,
    pub min_notional: Decimal,
}
impl InventoryConfig {
    pub fn new(min_notional: Decimal) -> Self {
        Self {
            size_boost: Decimal::ONE,
            min_notional,
        }
    }
}
#[derive(Debug, Clone)]
pub struct InventoryState {
    /// Same single NT Portfolio observation supplied to the price owner.
    pub q: NetPositionBase,
    pub mid: MidPrice,
    /// Supplied by the target owner; never reconstructed from raw inventory here.
    pub q_eff: NetPositionBase,
    /// Unclipped standardized signals, not target-clipped values.
    pub raw_z_obi: Decimal,
    pub raw_z_ofi: Decimal,
    /// Signed prediction from the signal owner; zero is neutral.
    pub predicted_direction: Decimal,
    /// Already deduplicated NT occupancy; never reconstructed or incremented here.
    pub occupied_notional: Decimal,
    pub allocation: Decimal,
    /// Supplied by the MMRS model's VPIN policy snapshot.
    pub vpin_scale: Decimal,
    pub strong_pause: bool,
    pub all_cancel: bool,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum SideStatus {
    Active,
    DisabledBelowMinNotional,
    DisabledHardInventory,
    AllocationCritical,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StrategyIntent {
    Normal,
    /// Native reduce-only request on bids; never an execution command.
    ReduceOnlyBid,
    /// Native reduce-only request on asks; never an execution command.
    ReduceOnlyAsk,
    CancelAll,
    /// Strategy must ask NT to cancel/re-read; this is not an execution state.
    AllocationCritical,
}
#[derive(Debug, Clone)]
pub struct InventoryDecision {
    pub buy_budgets: Vec<Decimal>,
    pub sell_budgets: Vec<Decimal>,
    pub buy_status: SideStatus,
    pub sell_status: SideStatus,
    pub normalized_inventory: Decimal,
    pub utilization: Decimal,
    pub raw_scale: Decimal,
    pub min_scale: Decimal,
    pub scale: Decimal,
    pub intent: StrategyIntent,
}
fn checked(value: Option<Decimal>) -> Result<Decimal, String> {
    value.ok_or_else(|| "quantity policy decimal arithmetic failure".into())
}

/// Inputs are baseline per-level quote budgets, not execution permission.
/// MMRS owns shared utilization scaling and final capital allocation admission.
/// Price/step feasibility is checked atomically by the supplied-price ladder.
pub fn decide(
    config: &InventoryConfig,
    state: &InventoryState,
    buy_baseline: &[Decimal],
    sell_baseline: &[Decimal],
) -> Result<InventoryDecision, String> {
    if config.size_boost < Decimal::ZERO
        || config.min_notional <= Decimal::ZERO
        || state.mid.0 <= Decimal::ZERO
        || state.allocation <= Decimal::ZERO
        || state.occupied_notional < Decimal::ZERO
        || state.vpin_scale <= Decimal::ZERO
        || state.vpin_scale > Decimal::ONE
        || buy_baseline.is_empty()
        || sell_baseline.is_empty()
        || buy_baseline
            .iter()
            .chain(sell_baseline)
            .any(|b| *b < config.min_notional)
    {
        return Err("invalid baseline per-level budget, units or allocation".into());
    }
    let q_max = checked(state.allocation.checked_div(state.mid.0))?;
    if q_max <= Decimal::ZERO {
        return Err("quantity capacity underflow".into());
    }
    let x = checked(state.q_eff.0.checked_div(q_max))?;
    let consistent = (state.raw_z_obi.abs() > Decimal::ONE || state.raw_z_ofi.abs() > Decimal::ONE)
        && ((state.q_eff.0 > Decimal::ZERO && state.predicted_direction < Decimal::ZERO)
            || (state.q_eff.0 < Decimal::ZERO && state.predicted_direction > Decimal::ZERO));
    let boost = if consistent {
        checked(config.size_boost.checked_mul(x.abs()))?
    } else {
        Decimal::ZERO
    };
    let weak_factor = checked(Decimal::ONE.checked_add(boost))?;
    let buy_factor = if state.q_eff.0 < Decimal::ZERO {
        weak_factor
    } else {
        Decimal::ONE
    };
    let sell_factor = if state.q_eff.0 > Decimal::ZERO {
        weak_factor
    } else {
        Decimal::ONE
    };
    let mut result = InventoryDecision {
        buy_budgets: Vec::new(),
        sell_budgets: Vec::new(),
        buy_status: SideStatus::AllocationCritical,
        sell_status: SideStatus::AllocationCritical,
        normalized_inventory: x,
        utilization: Decimal::ZERO,
        raw_scale: Decimal::ZERO,
        min_scale: Decimal::ZERO,
        scale: Decimal::ZERO,
        intent: StrategyIntent::AllocationCritical,
    };
    if state.all_cancel {
        result.buy_status = SideStatus::DisabledHardInventory;
        result.sell_status = SideStatus::DisabledHardInventory;
        result.intent = StrategyIntent::CancelAll;
        return Ok(result);
    }
    result.intent = StrategyIntent::Normal;
    let side =
        |baseline: &[Decimal], factor: Decimal| -> Result<(Vec<Decimal>, SideStatus), String> {
            let budgets = baseline
                .iter()
                .map(|b| checked(b.checked_mul(factor)))
                .collect::<Result<Vec<_>, _>>()?;
            // Entire below-min side is NORMAL disabled BEFORE the common floor.
            if budgets.iter().any(|b| *b < config.min_notional) {
                Ok((Vec::new(), SideStatus::DisabledBelowMinNotional))
            } else {
                Ok((budgets, SideStatus::Active))
            }
        };
    (result.buy_budgets, result.buy_status) = side(buy_baseline, buy_factor)?;
    (result.sell_budgets, result.sell_status) = side(sell_baseline, sell_factor)?;
    // VPIN scales both enabled sides; strong pause blocks only raw-q accumulation.
    for budget in result
        .buy_budgets
        .iter_mut()
        .chain(&mut result.sell_budgets)
    {
        *budget = checked(budget.checked_mul(state.vpin_scale))?;
    }
    if state.strong_pause {
        if state.q.0 > Decimal::ZERO {
            result.buy_budgets.clear();
            result.buy_status = SideStatus::DisabledHardInventory;
        } else if state.q.0 < Decimal::ZERO {
            result.sell_budgets.clear();
            result.sell_status = SideStatus::DisabledHardInventory;
        } else {
            result.buy_budgets.clear();
            result.sell_budgets.clear();
            result.buy_status = SideStatus::DisabledHardInventory;
            result.sell_status = SideStatus::DisabledHardInventory;
        }
    }
    let hard_limit = checked(q_max.checked_mul(Decimal::new(65, 2)))?;
    if state.q.0.abs() > hard_limit {
        // Hard safety uses RAW inventory even when the target reverses q_eff.
        if state.q.0 > Decimal::ZERO {
            result.buy_budgets.clear();
            result.buy_status = SideStatus::DisabledHardInventory;
            result.intent = StrategyIntent::ReduceOnlyAsk;
        } else {
            result.sell_budgets.clear();
            result.sell_status = SideStatus::DisabledHardInventory;
            result.intent = StrategyIntent::ReduceOnlyBid;
        }
    }
    let reduce_only = matches!(
        result.intent,
        StrategyIntent::ReduceOnlyBid | StrategyIntent::ReduceOnlyAsk
    );
    if reduce_only {
        let budgets = if result.buy_budgets.is_empty() {
            &result.sell_budgets
        } else {
            &result.buy_budgets
        };
        let admitted = RiskLimits::check_reduce_only_budget(state.q.0, state.mid.0, budgets)
            .map_err(|error| error.to_string())?;
        result.utilization = checked(state.occupied_notional.checked_div(state.allocation))?;
        result.raw_scale = Decimal::ONE;
        result.min_scale = Decimal::ONE;
        result.scale = Decimal::ONE;
        if !admitted {
            result.buy_status = SideStatus::AllocationCritical;
            result.sell_status = SideStatus::AllocationCritical;
            result.intent = StrategyIntent::AllocationCritical;
            result.buy_budgets.clear();
            result.sell_budgets.clear();
        }
        return Ok(result);
    }
    let proof = RiskLimits::check_capital_allocation(
        state.occupied_notional,
        state.allocation,
        config.min_notional,
        &result.buy_budgets,
        &result.sell_budgets,
    )
    .map_err(|error| error.to_string())?;
    result.utilization = proof.utilization;
    result.raw_scale = proof.raw_scale;
    result.min_scale = proof.min_scale;
    result.scale = proof.scale;
    if !proof.admitted {
        result.buy_status = SideStatus::AllocationCritical;
        result.sell_status = SideStatus::AllocationCritical;
        result.intent = StrategyIntent::AllocationCritical;
        result.buy_budgets.clear();
        result.sell_budgets.clear();
        return Ok(result);
    }

    result.buy_budgets = proof.buy_budgets;
    result.sell_budgets = proof.sell_budgets;
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn native_common_scale_applies_once_after_consistent_weak_tilt_and_hard_selection() {
        let d = |value: &str| value.parse::<Decimal>().unwrap();
        let mut state = InventoryState {
            q: NetPositionBase(d("0")),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d("5")),
            raw_z_obi: d("2"),
            raw_z_ofi: d("0"),
            predicted_direction: d("-1"),
            occupied_notional: d("900"),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        };
        let config = InventoryConfig::new(d("5"));
        let result = decide(&config, &state, &[d("20"), d("40")], &[d("20")]).unwrap();
        assert_eq!(result.scale, d("0.5"));
        assert_eq!(result.buy_budgets, vec![d("10"), d("20")]);
        assert_eq!(result.sell_budgets, vec![d("15")]);
        // Disabled hard side does not enter native common-floor calculation.
        state.q = NetPositionBase(d("7"));
        state.occupied_notional = d("500");
        let result = decide(&config, &state, &[d("5")], &[d("20")]).unwrap();
        assert_eq!(result.intent, StrategyIntent::ReduceOnlyAsk);
        assert_eq!(result.buy_status, SideStatus::DisabledHardInventory);
        assert!(result.buy_budgets.is_empty());
        assert_eq!(result.scale, d("1"));
        assert_eq!(result.sell_budgets, vec![d("30")]);
    }

    #[test]
    fn over_cap_reduce_only_budget_is_admitted_but_zero_position_is_rejected() {
        let d = |value: &str| value.parse::<Decimal>().unwrap();
        let config = InventoryConfig::new(d("5"));
        let mut state = InventoryState {
            q: NetPositionBase(d("10")),
            mid: MidPrice(d("100")),
            q_eff: NetPositionBase(d("10")),
            raw_z_obi: d("0"),
            raw_z_ofi: d("0"),
            predicted_direction: d("0"),
            occupied_notional: d("1000"),
            allocation: d("1000"),
            vpin_scale: d("1"),
            strong_pause: false,
            all_cancel: false,
        };
        let admitted = decide(&config, &state, &[d("5")], &[d("5")]).unwrap();
        assert_eq!(admitted.intent, StrategyIntent::ReduceOnlyAsk);
        assert_eq!(admitted.sell_budgets, vec![d("5")]);
        assert_eq!(admitted.buy_budgets, Vec::<Decimal>::new());

        state.q = NetPositionBase(d("0"));
        let rejected = decide(&config, &state, &[d("5")], &[d("5")]).unwrap();
        assert_eq!(rejected.intent, StrategyIntent::AllocationCritical);
        assert!(rejected.buy_budgets.is_empty() && rejected.sell_budgets.is_empty());
    }
}
