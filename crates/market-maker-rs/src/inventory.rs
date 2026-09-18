#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InventoryState {
    TargetZone,
    SoftBand,
    HardLimit,
    Emergency,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InventoryAction {
    Buy,
    Sell,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InventoryError {
    InvalidConfiguration,
    NonFiniteInventory,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct InventoryRisk {
    target: f64,
    soft_band: f64,
    hard_limit: f64,
}

impl InventoryRisk {
    pub fn new(target: f64, soft_band: f64, hard_limit: f64) -> Result<Self, InventoryError> {
        if !target.is_finite()
            || !soft_band.is_finite()
            || !hard_limit.is_finite()
            || soft_band <= 0.0
            || hard_limit <= soft_band
            || target.abs() >= hard_limit
        {
            return Err(InventoryError::InvalidConfiguration);
        }
        Ok(Self {
            target,
            soft_band,
            hard_limit,
        })
    }

    pub fn classify(&self, inventory: f64) -> InventoryState {
        if !inventory.is_finite() {
            return InventoryState::Emergency;
        }
        let distance = (inventory - self.target).abs();
        if distance <= self.soft_band {
            InventoryState::SoftBand
        } else if distance < self.hard_limit {
            InventoryState::HardLimit
        } else {
            InventoryState::Emergency
        }
    }

    pub fn action(&self, inventory: f64, action: InventoryAction) -> InventoryState {
        if !inventory.is_finite() {
            return InventoryState::Emergency;
        }
        let increases_exposure = match action {
            InventoryAction::Buy => inventory >= self.target,
            InventoryAction::Sell => inventory <= self.target,
        };
        if increases_exposure && (inventory - self.target).abs() >= self.hard_limit {
            InventoryState::Emergency
        } else if !increases_exposure {
            InventoryState::TargetZone
        } else if (inventory - self.target).abs() >= self.soft_band {
            InventoryState::HardLimit
        } else {
            InventoryState::SoftBand
        }
    }
}
