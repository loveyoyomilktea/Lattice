use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InstrumentState {
    Active,
    Draining,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UniverseError {
    EmptyInstrument,
    AlreadyExists,
    NotFound,
    MustDrainBeforeRemoval,
    OwnedOrdersRemain,
    NonzeroPositionRemains,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Universe {
    instruments: BTreeMap<String, InstrumentState>,
}

impl Universe {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn len(&self) -> usize {
        self.instruments.len()
    }

    pub fn is_empty(&self) -> bool {
        self.instruments.is_empty()
    }

    pub fn contains(&self, instrument: &str) -> bool {
        self.instruments.contains_key(instrument)
    }

    pub fn state(&self, instrument: &str) -> Option<InstrumentState> {
        self.instruments.get(instrument).copied()
    }

    pub fn set_state(
        &mut self,
        instrument: &str,
        state: InstrumentState,
    ) -> Result<(), UniverseError> {
        let current = self
            .instruments
            .get_mut(instrument)
            .ok_or(UniverseError::NotFound)?;
        *current = state;
        Ok(())
    }

    pub fn add(&mut self, instrument: &str, state: InstrumentState) -> Result<(), UniverseError> {
        if instrument.is_empty() {
            return Err(UniverseError::EmptyInstrument);
        }
        if self.instruments.contains_key(instrument) {
            return Err(UniverseError::AlreadyExists);
        }
        self.instruments.insert(instrument.to_owned(), state);
        Ok(())
    }

    pub fn remove_reconciled(
        &mut self,
        instrument: &str,
        owned_open_orders: usize,
        nonzero_positions: usize,
    ) -> Result<(), UniverseError> {
        if !self.contains(instrument) {
            return Err(UniverseError::NotFound);
        }
        if self.state(instrument) != Some(InstrumentState::Draining) {
            return Err(UniverseError::MustDrainBeforeRemoval);
        }
        if owned_open_orders > 0 {
            return Err(UniverseError::OwnedOrdersRemain);
        }
        if nonzero_positions > 0 {
            return Err(UniverseError::NonzeroPositionRemains);
        }
        self.instruments.remove(instrument);
        Ok(())
    }

    pub fn remove(&mut self, instrument: &str) -> Result<(), UniverseError> {
        match self.instruments.get(instrument) {
            None => return Err(UniverseError::NotFound),
            Some(InstrumentState::Active) => return Err(UniverseError::MustDrainBeforeRemoval),
            Some(InstrumentState::Draining) => {}
        }
        self.instruments.remove(instrument);
        Ok(())
    }

    pub fn apply_transaction(&mut self, changes: &[(&str, bool)]) -> Result<(), UniverseError> {
        let mut candidate = self.clone();
        for (instrument, add) in changes {
            if *add {
                candidate.add(instrument, InstrumentState::Active)?;
            } else {
                candidate.remove(instrument)?;
            }
        }
        *self = candidate;
        Ok(())
    }
}
