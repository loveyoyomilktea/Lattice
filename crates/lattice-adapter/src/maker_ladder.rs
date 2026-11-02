//! Supplied-price quantity allocator, not a price or execution owner.
//! Native check before rebuild: reuse previous build_ladder's weight allocation,
//! budget conservation and step floor. MMRS scale_order_size is risk clipping,
//! not a per-level supplied-price allocator. No new parallel Python algorithm.
use market_maker_rs::Decimal;
use std::fmt;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Side {
    Bid,
    Ask,
}
#[derive(Debug, Clone, PartialEq)]
pub struct PricedLevel {
    pub price: Decimal,
    pub weight: Decimal,
}
#[derive(Debug, Clone, PartialEq)]
pub struct LadderConfig {
    pub symbol: String,
    pub side: Side,
    pub side_budget: Decimal,
    pub step_size: Decimal,
    pub min_quantity: Decimal,
    pub min_notional: Decimal,
    pub levels: Vec<PricedLevel>,
}
#[derive(Debug, Clone, PartialEq)]
pub struct LadderLevel {
    pub side: Side,
    pub level: usize,
    pub price: Decimal,
    pub quantity: Decimal,
    pub notional: Decimal,
}
#[derive(Debug, Clone, PartialEq)]
pub struct FloorViolation {
    pub symbol: String,
    pub side: Side,
    pub level: usize,
    pub side_budget: Decimal,
    pub allocated_budget: Decimal,
    pub weight: Decimal,
    pub weight_total: Decimal,
    pub price: Decimal,
    pub step: Decimal,
    pub min_quantity: Decimal,
    pub min_notional: Decimal,
    pub quantity: Decimal,
    pub notional: Decimal,
}
#[derive(Debug, Clone, PartialEq)]
pub enum LadderError {
    Invalid(String),
    Arithmetic,
    BelowMinimum(FloorViolation),
}
impl fmt::Display for LadderError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{self:?}")
    }
}
impl std::error::Error for LadderError {}
fn checked(value: Option<Decimal>) -> Result<Decimal, LadderError> {
    value.ok_or(LadderError::Arithmetic)
}

/// Allocate an ACTIVE side atomically. Disabled sides are not passed here.
/// Caller owns price generation and carries q/C/u/tilt/k decision provenance;
/// the rich error supplies exact venue/level facts to join to that context.
pub fn build_ladder(c: &LadderConfig) -> Result<Vec<LadderLevel>, LadderError> {
    if c.symbol.is_empty()
        || c.levels.is_empty()
        || c.side_budget <= Decimal::ZERO
        || c.step_size <= Decimal::ZERO
        || c.min_quantity <= Decimal::ZERO
        || c.min_notional <= Decimal::ZERO
        || c.levels
            .iter()
            .any(|l| l.price <= Decimal::ZERO || l.weight <= Decimal::ZERO)
    {
        return Err(LadderError::Invalid(
            "active side requires positive budgets, prices, weights and venue limits".into(),
        ));
    }
    let weight_total = c.levels.iter().try_fold(Decimal::ZERO, |total, l| {
        checked(total.checked_add(l.weight))
    })?;
    let budgets = c
        .levels
        .iter()
        .map(|spec| {
            checked(checked(c.side_budget.checked_mul(spec.weight))?.checked_div(weight_total))
        })
        .collect::<Result<Vec<_>, _>>()?;
    allocate_budgets(c, &budgets, weight_total, false)
}

/// Baseline is authoritative; weights may describe it, never redistribute it.
pub fn validate_baseline_weights(
    baseline: &[Decimal],
    weights: &[Decimal],
) -> Result<(), LadderError> {
    if baseline.is_empty()
        || baseline.len() != weights.len()
        || baseline.iter().chain(weights).any(|v| *v <= Decimal::ZERO)
    {
        return Err(LadderError::Invalid(
            "baseline and weights must be positive and proportional".into(),
        ));
    }
    for (budget, weight) in baseline.iter().zip(weights) {
        if checked(budget.checked_mul(weights[0]))? != checked(weight.checked_mul(baseline[0]))? {
            return Err(LadderError::Invalid(
                "weights must be proportional to authoritative baseline budgets".into(),
            ));
        }
    }
    Ok(())
}

/// Consume inventory's exact per-level caps; never sum and redistribute them.
/// Config weights carry budget provenance only, not an allocation instruction.
pub fn build_ladder_with_budgets(
    c: &LadderConfig,
    budgets: &[Decimal],
) -> Result<Vec<LadderLevel>, LadderError> {
    if c.symbol.is_empty()
        || c.levels.is_empty()
        || c.levels.len() != budgets.len()
        || c.step_size <= Decimal::ZERO
        || c.min_quantity <= Decimal::ZERO
        || c.min_notional <= Decimal::ZERO
        || c.levels.iter().any(|l| l.price <= Decimal::ZERO)
        || budgets.iter().any(|b| *b <= Decimal::ZERO)
    {
        return Err(LadderError::Invalid(
            "active side requires positive explicit budgets, prices and venue limits".into(),
        ));
    }
    let total = budgets
        .iter()
        .try_fold(Decimal::ZERO, |sum, b| checked(sum.checked_add(*b)))?;
    let mut explicit = c.clone();
    explicit.side_budget = total;
    for (level, budget) in explicit.levels.iter_mut().zip(budgets) {
        level.weight = *budget;
    }
    allocate_budgets(&explicit, budgets, total, true)
}

fn allocate_budgets(
    c: &LadderConfig,
    budgets: &[Decimal],
    weight_total: Decimal,
    explicit: bool,
) -> Result<Vec<LadderLevel>, LadderError> {
    let mut remaining = c.side_budget;
    let mut levels = Vec::with_capacity(c.levels.len());
    for (index, (spec, budget)) in c.levels.iter().zip(budgets).enumerate() {
        // Legacy weighted allocation retains its total cap. Explicit allocations
        // must fit unchanged, not borrow another level's unspent budget.
        let allocated = if explicit {
            if *budget > remaining {
                return Err(LadderError::Arithmetic);
            }
            *budget
        } else {
            (*budget).min(remaining)
        };
        let units =
            checked(checked(allocated.checked_div(spec.price))?.checked_div(c.step_size))?.floor();
        let mut quantity = checked(units.checked_mul(c.step_size))?;
        let mut notional = checked(quantity.checked_mul(spec.price))?;
        // Preserve original exact cap guard: finite Decimal division may round
        // UP before floor; downstep only, never repair by enlarging a quantity.
        if notional > allocated {
            quantity = checked(quantity.checked_sub(c.step_size))?.max(Decimal::ZERO);
            notional = checked(quantity.checked_mul(spec.price))?;
        }
        if notional > allocated {
            return Err(LadderError::Arithmetic);
        }
        if quantity <= Decimal::ZERO || quantity < c.min_quantity || notional < c.min_notional {
            return Err(LadderError::BelowMinimum(FloorViolation {
                symbol: c.symbol.clone(),
                side: c.side,
                level: index,
                side_budget: c.side_budget,
                allocated_budget: allocated,
                weight: spec.weight,
                weight_total,
                price: spec.price,
                step: c.step_size,
                min_quantity: c.min_quantity,
                min_notional: c.min_notional,
                quantity,
                notional,
            }));
        }
        remaining = checked(remaining.checked_sub(notional))?;
        // Supplied levels stay distinct; no silent merge or omission.
        levels.push(LadderLevel {
            side: c.side,
            level: index,
            price: spec.price,
            quantity,
            notional,
        });
    }
    Ok(levels)
}
