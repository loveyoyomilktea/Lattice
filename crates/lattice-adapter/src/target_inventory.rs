//! Authorized Target Inventory projection. Pure intent, never a position ledger.
//! Raw standardized OBI/OFI originate in the MMRS analytics owner. NT supplies
//! the one account-scoped current position and current mark. This module is
//! the sole owner of the user-authorized target formula, not a bridge fallback.
use market_maker_rs::Decimal;

/// Stateless action intent from the sole SIM signal producer. No fill window.
pub struct CircuitAction {
    pub half_spread_multiplier: u32,
    pub size_boost_enabled: bool,
}
impl CircuitAction {
    pub fn from_sim(level: Option<u8>) -> Self {
        Self {
            half_spread_multiplier: if level.is_some_and(|value| value > 0) {
                2
            } else {
                1
            },
            size_boost_enabled: level == Some(0),
        }
    }
}

pub struct TargetInventory {
    pub q_max: Decimal,
    pub target: Decimal,
    pub effective: Decimal,
}
impl TargetInventory {
    pub fn predicted_direction(z_obi: Decimal, z_ofi: Decimal) -> Result<Decimal, &'static str> {
        let signal = z_obi.checked_add(z_ofi).ok_or("TARGET_ARITHMETIC")?;
        Ok(if signal > Decimal::ZERO {
            Decimal::ONE
        } else if signal < Decimal::ZERO {
            -Decimal::ONE
        } else {
            Decimal::ZERO
        })
    }

    pub fn calculate(
        current: Decimal,
        capital: Decimal,
        mark: Decimal,
        z_obi: Decimal,
        z_ofi: Decimal,
    ) -> Result<Self, &'static str> {
        if capital <= Decimal::ZERO || mark <= Decimal::ZERO {
            return Err("TARGET_REQUIRES_POSITIVE_CAPITAL_AND_MARK");
        }
        let q_max = capital.checked_div(mark).ok_or("TARGET_ARITHMETIC")?;
        if q_max <= Decimal::ZERO {
            return Err("TARGET_CAPACITY_UNDERFLOW");
        }
        let half = Decimal::new(5, 1);
        let cap = Decimal::new(3, 1);
        let signal = z_obi
            .checked_mul(half)
            .and_then(|a| z_ofi.checked_mul(half).and_then(|b| a.checked_add(b)))
            .ok_or("TARGET_ARITHMETIC")?
            .clamp(-cap, cap);
        let target = q_max.checked_mul(signal).ok_or("TARGET_ARITHMETIC")?;
        let effective = current.checked_sub(target).ok_or("TARGET_ARITHMETIC")?;
        Ok(Self {
            q_max,
            target,
            effective,
        })
    }
}
