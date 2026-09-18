#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum FlattenError {
    InvalidQuantity,
    Overfill,
    Overflatten,
    PendingExceedsExposure,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct FlattenTracker {
    target_quantity: f64,
    entry_filled: f64,
    flatten_filled: f64,
    flatten_pending: f64,
}

impl FlattenTracker {
    pub fn new(target_quantity: f64) -> Result<Self, FlattenError> {
        if !target_quantity.is_finite() || target_quantity <= 0.0 {
            return Err(FlattenError::InvalidQuantity);
        }
        Ok(Self {
            target_quantity,
            entry_filled: 0.0,
            flatten_filled: 0.0,
            flatten_pending: 0.0,
        })
    }

    pub fn record_entry_fill(&mut self, quantity: f64) -> Result<Option<f64>, FlattenError> {
        if !quantity.is_finite() || quantity <= 0.0 {
            return Err(FlattenError::InvalidQuantity);
        }
        self.entry_filled += quantity;
        if self.entry_filled > self.target_quantity + 1e-12 {
            return Err(FlattenError::Overfill);
        }
        Ok(self.uncovered_quantity())
    }

    pub fn finalize_entry(&mut self) -> Result<(), FlattenError> {
        if self.entry_filled <= 0.0 {
            return Err(FlattenError::InvalidQuantity);
        }
        self.target_quantity = self.entry_filled;
        Ok(())
    }

    pub fn record_flatten_submit(&mut self, quantity: f64) -> Result<(), FlattenError> {
        if !quantity.is_finite() || quantity <= 0.0 {
            return Err(FlattenError::InvalidQuantity);
        }
        if quantity > self.uncovered_quantity().unwrap_or(0.0) + 1e-12 {
            return Err(FlattenError::PendingExceedsExposure);
        }
        self.flatten_pending += quantity;
        Ok(())
    }

    pub fn record_flatten_fill(&mut self, quantity: f64) -> Result<(), FlattenError> {
        if !quantity.is_finite() || quantity <= 0.0 {
            return Err(FlattenError::InvalidQuantity);
        }
        if quantity > self.flatten_pending + 1e-12 {
            return Err(FlattenError::Overflatten);
        }
        self.flatten_pending -= quantity;
        self.flatten_filled += quantity;
        if self.flatten_filled > self.entry_filled + 1e-12 {
            return Err(FlattenError::Overflatten);
        }
        Ok(())
    }

    pub fn is_flat(&self) -> bool {
        self.entry_filled + 1e-12 >= self.target_quantity
            && (self.entry_filled - self.flatten_filled).abs() <= 1e-12
            && self.flatten_pending.abs() <= 1e-12
    }

    fn uncovered_quantity(&self) -> Option<f64> {
        let remaining = self.entry_filled - self.flatten_filled - self.flatten_pending;
        (remaining > 1e-12).then_some(remaining)
    }
}
