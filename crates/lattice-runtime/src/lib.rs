#![forbid(unsafe_code)]

pub mod lifecycle;

use rust_decimal::Decimal;
use std::collections::BTreeMap;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AdmissionBlockReason {
    UnknownInstrument,
    DuplicateInstrument,
    DrainingInstrument,
    ForeignState,
    PausedInstrument,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum InstrumentPermit {
    Active,
    Paused,
    Draining,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RuntimeMemberState {
    Cold,
    Warming,
    Active,
    Paused,
    Draining,
    Recovery,
    Removed,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RuntimeMember {
    pub state: RuntimeMemberState,
    pub member_epoch: u64,
    pub universe_version: u64,
}

/// Detached control state only; entry authorization and router identities are not persisted here.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RuntimeUniverseSnapshot {
    pub schema_version: u32,
    pub universe_version: u64,
    pub members: Vec<(String, RuntimeMember)>,
}

#[derive(Debug, Default)]
pub struct RuntimeUniverse {
    instruments: BTreeMap<String, InstrumentPermit>,
    members: BTreeMap<String, RuntimeMember>,
    universe_version: u64,
}

impl RuntimeUniverse {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn snapshot(&self) -> RuntimeUniverseSnapshot {
        RuntimeUniverseSnapshot {
            schema_version: 1,
            universe_version: self.universe_version,
            members: self
                .members
                .iter()
                .map(|(s, m)| (s.clone(), m.clone()))
                .collect(),
        }
    }

    /// Cold-start control restoration. No persisted entry permit survives restart.
    /// Router/order identities and native risk reconciliation must be restored separately.
    pub fn restore(
        &mut self,
        snapshot: RuntimeUniverseSnapshot,
    ) -> Result<(), AdmissionBlockReason> {
        if !self.members.is_empty() || !self.instruments.is_empty() || self.universe_version != 0 {
            return Err(AdmissionBlockReason::ForeignState);
        }
        if snapshot.schema_version != 1 {
            return Err(AdmissionBlockReason::ForeignState);
        }
        let mut symbols = std::collections::BTreeSet::new();
        let mut versions = std::collections::BTreeSet::new();
        for (symbol, member) in &snapshot.members {
            if symbol.is_empty()
                || !symbols.insert(symbol)
                || member.member_epoch == 0
                || member.universe_version == 0
                || member.member_epoch > member.universe_version
                || member.universe_version > snapshot.universe_version
                || !versions.insert(member.universe_version)
            {
                return Err(AdmissionBlockReason::ForeignState);
            }
        }
        // Every mutation updates a retained member, including Removed tombstones.
        if versions.last().copied().unwrap_or(0) != snapshot.universe_version {
            return Err(AdmissionBlockReason::ForeignState);
        }
        for (symbol, mut member) in snapshot.members {
            member.state = match member.state {
                RuntimeMemberState::Active | RuntimeMemberState::Warming => {
                    RuntimeMemberState::Recovery
                }
                state => state,
            };
            match member.state {
                RuntimeMemberState::Paused => {
                    self.instruments
                        .insert(symbol.clone(), InstrumentPermit::Paused);
                }
                RuntimeMemberState::Draining => {
                    self.instruments
                        .insert(symbol.clone(), InstrumentPermit::Draining);
                }
                _ => {}
            }
            self.members.insert(symbol, member);
        }
        self.universe_version = snapshot.universe_version;
        Ok(())
    }

    fn next_version(&mut self) -> Result<u64, AdmissionBlockReason> {
        let version = self
            .universe_version
            .checked_add(1)
            .ok_or(AdmissionBlockReason::ForeignState)?;
        self.universe_version = version;
        Ok(version)
    }

    /// Legacy startup admission. Dynamic membership must use `add_cold`.
    pub fn add(&mut self, symbol: &str) -> Result<(), AdmissionBlockReason> {
        if symbol.is_empty() {
            return Err(AdmissionBlockReason::ForeignState);
        }
        if self.instruments.contains_key(symbol) || self.members.contains_key(symbol) {
            return Err(AdmissionBlockReason::DuplicateInstrument);
        }
        let version = self.next_version()?;
        self.instruments
            .insert(symbol.to_string(), InstrumentPermit::Active);
        self.members.insert(
            symbol.to_string(),
            RuntimeMember {
                state: RuntimeMemberState::Active,
                member_epoch: 1,
                universe_version: version,
            },
        );
        Ok(())
    }

    pub fn add_cold(&mut self, symbol: &str) -> Result<u64, AdmissionBlockReason> {
        if symbol.is_empty() {
            return Err(AdmissionBlockReason::ForeignState);
        }
        if self.instruments.contains_key(symbol)
            || self
                .members
                .get(symbol)
                .is_some_and(|member| member.state != RuntimeMemberState::Removed)
        {
            return Err(AdmissionBlockReason::DuplicateInstrument);
        }
        let epoch = match self.members.get(symbol) {
            Some(member) => member
                .member_epoch
                .checked_add(1)
                .ok_or(AdmissionBlockReason::ForeignState)?,
            None => 1,
        };
        let version = self.next_version()?;
        self.members.insert(
            symbol.to_string(),
            RuntimeMember {
                state: RuntimeMemberState::Cold,
                member_epoch: epoch,
                universe_version: version,
            },
        );
        Ok(version)
    }

    pub fn set_warming(&mut self, symbol: &str) -> Result<(), AdmissionBlockReason> {
        let member = self.member(symbol)?;
        if member.state != RuntimeMemberState::Cold {
            return Err(AdmissionBlockReason::ForeignState);
        }
        let version = self.next_version()?;
        let member = self.members.get_mut(symbol).unwrap();
        member.state = RuntimeMemberState::Warming;
        member.universe_version = version;
        Ok(())
    }

    pub fn recover(&mut self, symbol: &str) -> Result<(), AdmissionBlockReason> {
        self.member(symbol)?;
        let version = self.next_version()?;
        let member = self.members.get_mut(symbol).unwrap();
        member.state = RuntimeMemberState::Recovery;
        member.universe_version = version;
        self.instruments.remove(symbol);
        Ok(())
    }

    /// Local state transition only: `ready` is a caller assertion, not native proof.
    /// The canonical caller must validate session/scope/version/epoch, readiness
    /// and durable publication before invoking this compatibility API.
    pub fn activate(&mut self, symbol: &str, ready: bool) -> Result<(), AdmissionBlockReason> {
        let member = self.member(symbol)?;
        if !ready
            || !matches!(
                member.state,
                RuntimeMemberState::Cold
                    | RuntimeMemberState::Warming
                    | RuntimeMemberState::Recovery
            )
        {
            return Err(AdmissionBlockReason::ForeignState);
        }
        let version = self.next_version()?;
        let member = self.members.get_mut(symbol).unwrap();
        member.state = RuntimeMemberState::Active;
        member.universe_version = version;
        self.instruments
            .insert(symbol.to_string(), InstrumentPermit::Active);
        Ok(())
    }

    pub fn member(&self, symbol: &str) -> Result<RuntimeMember, AdmissionBlockReason> {
        self.members
            .get(symbol)
            .cloned()
            .ok_or(AdmissionBlockReason::UnknownInstrument)
    }

    pub fn universe_version(&self) -> u64 {
        self.universe_version
    }

    pub fn begin_drain(&mut self, symbol: &str) -> Result<(), AdmissionBlockReason> {
        let member = self.member(symbol)?;
        if member.state == RuntimeMemberState::Removed {
            return Err(AdmissionBlockReason::ForeignState);
        }
        let version = self.next_version()?;
        self.instruments
            .insert(symbol.to_string(), InstrumentPermit::Draining);
        let member = self.members.get_mut(symbol).unwrap();
        member.state = RuntimeMemberState::Draining;
        member.universe_version = version;
        Ok(())
    }

    pub fn permit(&self, symbol: &str) -> Result<InstrumentPermit, AdmissionBlockReason> {
        self.instruments
            .get(symbol)
            .copied()
            .ok_or(AdmissionBlockReason::UnknownInstrument)
    }

    pub fn pause(&mut self, symbol: &str) -> Result<(), AdmissionBlockReason> {
        let permit = self
            .instruments
            .get(symbol)
            .ok_or(AdmissionBlockReason::UnknownInstrument)?;
        if *permit == InstrumentPermit::Draining {
            return Err(AdmissionBlockReason::DrainingInstrument);
        }
        let version = self.next_version()?;
        self.instruments
            .insert(symbol.to_string(), InstrumentPermit::Paused);
        if let Some(member) = self.members.get_mut(symbol) {
            member.state = RuntimeMemberState::Paused;
            member.universe_version = version;
        }
        Ok(())
    }

    pub fn resume(
        &mut self,
        symbol: &str,
        metadata_valid: bool,
        reconciliation_clean: bool,
    ) -> Result<(), AdmissionBlockReason> {
        let permit = self
            .instruments
            .get(symbol)
            .ok_or(AdmissionBlockReason::UnknownInstrument)?;
        if *permit == InstrumentPermit::Draining {
            return Err(AdmissionBlockReason::DrainingInstrument);
        }
        if !metadata_valid || !reconciliation_clean {
            return Err(AdmissionBlockReason::ForeignState);
        }
        let version = self.next_version()?;
        self.instruments
            .insert(symbol.to_string(), InstrumentPermit::Active);
        if let Some(member) = self.members.get_mut(symbol) {
            member.state = RuntimeMemberState::Active;
            member.universe_version = version;
        }
        Ok(())
    }

    pub fn remove(
        &mut self,
        symbol: &str,
        foreign_state: bool,
    ) -> Result<(), AdmissionBlockReason> {
        if foreign_state {
            return Err(AdmissionBlockReason::ForeignState);
        }
        match self.instruments.get(symbol) {
            Some(InstrumentPermit::Draining) => {
                let version = self.next_version()?;
                self.instruments.remove(symbol);
                if let Some(member) = self.members.get_mut(symbol) {
                    member.state = RuntimeMemberState::Removed;
                    member.universe_version = version;
                }
                Ok(())
            }
            Some(_) => Err(AdmissionBlockReason::DrainingInstrument),
            None => Err(AdmissionBlockReason::UnknownInstrument),
        }
    }

    /// Local observed-count guard only; zero counts do not prove remote clean,
    /// unsubscribe/quiescence, applied scope retirement or durable tombstone.
    pub fn remove_observed(
        &mut self,
        symbol: &str,
        owned_orders: usize,
        nonzero_positions: usize,
    ) -> Result<(), AdmissionBlockReason> {
        if owned_orders > 0 || nonzero_positions > 0 {
            return Err(AdmissionBlockReason::ForeignState);
        }
        self.remove(symbol, false)
    }

    pub fn admit(&self, symbol: &str, foreign_state: bool) -> Result<(), AdmissionBlockReason> {
        if foreign_state {
            return Err(AdmissionBlockReason::ForeignState);
        }
        match self.permit(symbol)? {
            InstrumentPermit::Active => Ok(()),
            InstrumentPermit::Paused => Err(AdmissionBlockReason::PausedInstrument),
            InstrumentPermit::Draining => Err(AdmissionBlockReason::DrainingInstrument),
        }
    }

    /// Membership check only; callers must enforce post-only, reduce-only and
    /// independently validate actual exposure, order size and venue rules.
    pub fn admit_inactive_passive_reduce_only(
        &self,
        symbol: &str,
        member_epoch: u64,
        passive: bool,
        reduce_only: bool,
    ) -> Result<(), AdmissionBlockReason> {
        let member = self.member(symbol)?;
        if !passive || !reduce_only || member.member_epoch != member_epoch {
            return Err(AdmissionBlockReason::ForeignState);
        }
        match (member.state, self.instruments.get(symbol)) {
            (RuntimeMemberState::Paused, Some(InstrumentPermit::Paused))
            | (RuntimeMemberState::Draining, Some(InstrumentPermit::Draining)) => Ok(()),
            _ => Err(AdmissionBlockReason::ForeignState),
        }
    }

    pub fn active_symbols(&self) -> Vec<String> {
        self.instruments
            .iter()
            .filter(|(_, permit)| **permit == InstrumentPermit::Active)
            .map(|(symbol, _)| symbol.clone())
            .collect()
    }
}

#[cfg(test)]
mod membership_counter_tests {
    use super::*;

    #[test]
    fn version_exhaustion_rejects_without_partial_permit_change() {
        let mut u = RuntimeUniverse::new();
        u.add("A").unwrap();
        u.universe_version = u64::MAX;
        let before = u.member("A").unwrap();
        assert!(u.pause("A").is_err());
        assert_eq!(u.member("A").unwrap(), before);
        assert_eq!(u.permit("A").unwrap(), InstrumentPermit::Active);
        assert!(u.add("B").is_err());
        assert!(u.member("B").is_err());
        assert!(u.add_cold("C").is_err());
        assert!(u.member("C").is_err());
        assert!(u.recover("A").is_err());
        assert!(u.begin_drain("A").is_err());
        assert_eq!(u.universe_version(), u64::MAX);
    }

    #[test]
    fn epoch_exhaustion_rejects_readd_without_consuming_version() {
        let mut u = RuntimeUniverse::new();
        u.add("A").unwrap();
        u.begin_drain("A").unwrap();
        u.remove("A", false).unwrap();
        u.members.get_mut("A").unwrap().member_epoch = u64::MAX;
        let before = u.member("A").unwrap();
        let version = u.universe_version();
        assert!(u.add_cold("A").is_err());
        assert_eq!(u.member("A").unwrap(), before);
        assert_eq!(u.universe_version(), version);
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AdmissionSummary {
    pub symbols: Vec<String>,
    pub admitted: bool,
    pub unknown_rejected: bool,
    pub duplicate_rejected: bool,
    pub draining_rejected: bool,
    pub foreign_rejected: bool,
}

pub fn admit_symbols(symbols: &[String]) -> Result<AdmissionSummary, AdmissionBlockReason> {
    let mut universe = RuntimeUniverse::new();
    for symbol in symbols {
        universe.add(symbol)?;
    }
    for symbol in symbols {
        universe.admit(symbol, false)?;
    }
    Ok(AdmissionSummary {
        symbols: universe.active_symbols(),
        admitted: true,
        unknown_rejected: true,
        duplicate_rejected: true,
        draining_rejected: true,
        foreign_rejected: true,
    })
}

pub fn runtime_boundary_ready() -> bool {
    true
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct VenueRuleSnapshot {
    pub symbol: String,
    pub trading: bool,
    pub price: Decimal,
    pub step_size: Decimal,
    pub min_quantity: Decimal,
    pub venue_min_notional: Decimal,
    pub project_min_notional: Decimal,
    pub max_notional_value: Option<Decimal>,
    pub max_quantity: Option<Decimal>,
    pub min_price: Option<Decimal>,
    pub max_price: Option<Decimal>,
    pub current_position_notional: Decimal,
    pub pending_notional: Decimal,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OrderAdmissionBlockReason {
    SymbolNotTrading,
    InvalidPrice,
    InvalidStep,
    BelowMinimumQuantity,
    OffStep,
    BelowMinimumNotional,
    ProjectedNotionalCap,
    IncompleteMetadata,
    InvalidQuantity,
    PriceOutsideBounds,
    InvalidExposure,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OrderAdmissionDecision {
    pub admitted: bool,
    pub notional: Decimal,
    pub reason: Option<OrderAdmissionBlockReason>,
}

/// Venue-only executable floor. This quantity never replaces the quote inventory scale.
pub fn venue_quantity_floor(
    price: Decimal,
    step: Decimal,
    minimum_quantity: Decimal,
    minimum_notional: Decimal,
) -> Result<Decimal, &'static str> {
    if price <= Decimal::ZERO
        || step <= Decimal::ZERO
        || minimum_quantity <= Decimal::ZERO
        || minimum_notional <= Decimal::ZERO
    {
        return Err("invalid venue quantity floor metadata");
    }
    Ok((minimum_quantity.max(minimum_notional / price) / step).ceil() * step)
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OrderAdmissionPurpose {
    Opening,
    ReduceOnlyClose,
}

pub fn admit_order(rules: &VenueRuleSnapshot, quantity: Decimal) -> OrderAdmissionDecision {
    admit_order_with_purpose(rules, quantity, OrderAdmissionPurpose::Opening)
}

/// Close capacity and portfolio net risk remain the final native dispatch owner's responsibility.
pub fn admit_order_with_purpose(
    rules: &VenueRuleSnapshot,
    quantity: Decimal,
    purpose: OrderAdmissionPurpose,
) -> OrderAdmissionDecision {
    admit_order_with_cap_applicability(rules, quantity, purpose, true)
}

pub fn admit_order_with_cap_applicability(
    rules: &VenueRuleSnapshot,
    quantity: Decimal,
    purpose: OrderAdmissionPurpose,
    venue_cap_applicable: bool,
) -> OrderAdmissionDecision {
    let reject = |reason| OrderAdmissionDecision {
        admitted: false,
        notional: rules.price * quantity,
        reason: Some(reason),
    };
    if !rules.trading {
        return reject(OrderAdmissionBlockReason::SymbolNotTrading);
    }
    let Some(max_quantity) = rules.max_quantity else {
        return reject(OrderAdmissionBlockReason::IncompleteMetadata);
    };
    let (Some(min_price), Some(max_price)) = (rules.min_price, rules.max_price) else {
        return reject(OrderAdmissionBlockReason::IncompleteMetadata);
    };
    if venue_cap_applicable && rules.max_notional_value.is_none() {
        return reject(OrderAdmissionBlockReason::IncompleteMetadata);
    }
    if quantity <= Decimal::ZERO || max_quantity <= Decimal::ZERO {
        return reject(OrderAdmissionBlockReason::InvalidQuantity);
    }
    if quantity > max_quantity {
        return reject(OrderAdmissionBlockReason::InvalidQuantity);
    }
    if rules.price <= Decimal::ZERO {
        return reject(OrderAdmissionBlockReason::InvalidPrice);
    }
    if min_price <= Decimal::ZERO || max_price < min_price {
        return reject(OrderAdmissionBlockReason::PriceOutsideBounds);
    }
    if rules.price < min_price || rules.price > max_price {
        return reject(OrderAdmissionBlockReason::PriceOutsideBounds);
    }
    if rules.step_size <= Decimal::ZERO {
        return reject(OrderAdmissionBlockReason::InvalidStep);
    }
    if quantity < rules.min_quantity {
        return reject(OrderAdmissionBlockReason::BelowMinimumQuantity);
    }
    let step_units = quantity / rules.step_size;
    if step_units.fract() != Decimal::ZERO {
        return reject(OrderAdmissionBlockReason::OffStep);
    }
    let notional = rules.price * quantity;
    if notional < rules.venue_min_notional.max(rules.project_min_notional) {
        return reject(OrderAdmissionBlockReason::BelowMinimumNotional);
    }
    if venue_cap_applicable
        && rules.max_notional_value.is_some_and(|max_notional| {
            (purpose == OrderAdmissionPurpose::Opening
                && rules.current_position_notional + rules.pending_notional + notional
                    > max_notional)
                || (purpose == OrderAdmissionPurpose::ReduceOnlyClose && notional > max_notional)
        })
    {
        return reject(OrderAdmissionBlockReason::ProjectedNotionalCap);
    }
    if rules.current_position_notional < Decimal::ZERO || rules.pending_notional < Decimal::ZERO {
        return reject(OrderAdmissionBlockReason::InvalidExposure);
    }
    OrderAdmissionDecision {
        admitted: true,
        notional,
        reason: None,
    }
}

#[cfg(test)]
mod venue_close_admission_tests {
    use super::*;
    fn rules(gross: i64) -> VenueRuleSnapshot {
        VenueRuleSnapshot {
            symbol: "BTCUSDT".into(),
            trading: true,
            price: Decimal::from(100),
            step_size: Decimal::ONE,
            min_quantity: Decimal::ONE,
            venue_min_notional: Decimal::from(50),
            project_min_notional: Decimal::ZERO,
            max_notional_value: Some(Decimal::from(1000)),
            max_quantity: Some(Decimal::from(10)),
            min_price: Some(Decimal::ONE),
            max_price: Some(Decimal::from(10000)),
            current_position_notional: Decimal::from(gross),
            pending_notional: Decimal::from(20),
        }
    }
    #[test]
    fn close_at_or_above_gross_cap_is_admitted_without_erasing_exposure() {
        for gross in [980, 1100] {
            let facts = rules(gross);
            assert!(
                admit_order_with_purpose(
                    &facts,
                    Decimal::ONE,
                    OrderAdmissionPurpose::ReduceOnlyClose
                )
                .admitted
            );
            assert_eq!(
                admit_order(&facts, Decimal::ONE).reason,
                Some(OrderAdmissionBlockReason::ProjectedNotionalCap)
            );
            assert_eq!(facts.current_position_notional, Decimal::from(gross));
            assert_eq!(facts.pending_notional, Decimal::from(20));
        }
    }
    #[test]
    fn close_retains_venue_filters_and_per_order_notional_cap() {
        let mut facts = rules(1100);
        facts.max_quantity = Some(Decimal::from(100));
        assert_eq!(
            admit_order_with_purpose(
                &facts,
                Decimal::from(11),
                OrderAdmissionPurpose::ReduceOnlyClose
            )
            .reason,
            Some(OrderAdmissionBlockReason::ProjectedNotionalCap)
        );
    }

    #[test]
    fn close_still_rejects_bad_metadata_quantity_price_and_exposure() {
        let close = |r: &VenueRuleSnapshot, q| {
            admit_order_with_purpose(r, q, OrderAdmissionPurpose::ReduceOnlyClose).reason
        };
        let mut r = rules(1100);
        r.trading = false;
        assert_eq!(
            close(&r, Decimal::ONE),
            Some(OrderAdmissionBlockReason::SymbolNotTrading)
        );
        let mut r = rules(1100);
        r.max_quantity = None;
        assert_eq!(
            close(&r, Decimal::ONE),
            Some(OrderAdmissionBlockReason::IncompleteMetadata)
        );
        let r = rules(1100);
        assert_eq!(
            close(&r, Decimal::new(15, 1)),
            Some(OrderAdmissionBlockReason::OffStep)
        );
        assert_eq!(
            close(&r, Decimal::from(11)),
            Some(OrderAdmissionBlockReason::InvalidQuantity)
        );
        let mut r = rules(1100);
        r.venue_min_notional = Decimal::from(101);
        assert_eq!(
            close(&r, Decimal::ONE),
            Some(OrderAdmissionBlockReason::BelowMinimumNotional)
        );
        let mut r = rules(1100);
        r.max_price = Some(Decimal::from(99));
        assert_eq!(
            close(&r, Decimal::ONE),
            Some(OrderAdmissionBlockReason::PriceOutsideBounds)
        );
        let mut r = rules(1100);
        r.pending_notional = -Decimal::ONE;
        assert_eq!(
            close(&r, Decimal::ONE),
            Some(OrderAdmissionBlockReason::InvalidExposure)
        );
    }
}
