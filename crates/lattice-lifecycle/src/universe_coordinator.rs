use lattice_core::universe::{InstrumentState, Universe, UniverseError};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum UniverseUpdateError {
    NotFound,
    AlreadyExists,
    NotDraining,
    OrdersRemain,
    PositionsRemain,
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct UniverseCoordinator {
    universe: Universe,
}

impl UniverseCoordinator {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn add(&mut self, instrument: &str) -> Result<(), UniverseUpdateError> {
        self.universe
            .add(instrument, InstrumentState::Active)
            .map_err(map_error)
    }

    pub fn contains(&self, instrument: &str) -> bool {
        self.universe.contains(instrument)
    }

    pub fn state(&self, instrument: &str) -> Option<InstrumentState> {
        self.universe.state(instrument)
    }

    pub fn begin_remove(&mut self, instrument: &str) -> Result<(), UniverseUpdateError> {
        self.universe
            .set_state(instrument, InstrumentState::Draining)
            .map_err(map_error)
    }

    pub fn finalize_remove(
        &mut self,
        instrument: &str,
        owned_open_orders: usize,
        nonzero_positions: usize,
    ) -> Result<(), UniverseUpdateError> {
        if owned_open_orders > 0 {
            return Err(UniverseUpdateError::OrdersRemain);
        }
        if nonzero_positions > 0 {
            return Err(UniverseUpdateError::PositionsRemain);
        }
        self.universe
            .remove_reconciled(instrument, 0, 0)
            .map_err(map_error)
    }
}

fn map_error(error: UniverseError) -> UniverseUpdateError {
    match error {
        UniverseError::NotFound => UniverseUpdateError::NotFound,
        UniverseError::AlreadyExists => UniverseUpdateError::AlreadyExists,
        UniverseError::MustDrainBeforeRemoval => UniverseUpdateError::NotDraining,
        UniverseError::OwnedOrdersRemain => UniverseUpdateError::OrdersRemain,
        UniverseError::NonzeroPositionRemains => UniverseUpdateError::PositionsRemain,
        UniverseError::EmptyInstrument => UniverseUpdateError::NotFound,
    }
}
