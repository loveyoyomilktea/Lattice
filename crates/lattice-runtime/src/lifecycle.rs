//! Identity/control only. NT Cache/Portfolio own orders, fills and positions.
use std::collections::{BTreeMap, BTreeSet, VecDeque};

/// Existing detached terminal wire tuple; naming does not change its ABI/ordering.
pub type TerminalFact = (String, bool, String, String, Option<String>, bool, bool);

#[derive(Debug)]
pub struct CanonicalLifecycleRouter {
    /// Historical identity; live membership is tracked separately.
    instruments: BTreeMap<String, String>,
    active_symbols: BTreeSet<String>,
    epochs: BTreeMap<String, u64>,
    order_epochs: BTreeMap<String, u64>,
    orders: BTreeMap<String, (String, String)>,
    cycles: BTreeMap<String, u64>,
    terminal: BTreeSet<String>,
    account_block: Option<String>,
    strategy_id: String,
    recovery_required: bool,
    history_capacity: usize,
    completed: VecDeque<String>,
    epoch_floor: u64,
    cycle_floor: u64,
    compacted: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LifecycleRoutingSnapshot {
    pub schema_version: u32,
    pub strategy_id: String,
    pub instruments: BTreeMap<String, String>,
    pub orders: BTreeMap<String, (String, String)>,
    pub terminal: Vec<String>,
    pub account_block: Option<String>,
    pub active_symbols: Vec<String>,
    pub epochs: BTreeMap<String, u64>,
    pub order_epochs: BTreeMap<String, u64>,
    pub cycles: BTreeMap<String, u64>,
    pub recovery_required: bool,
}

/// Full compacted identity checkpoint. Legacy snapshots omit fences and must
/// not be used after compaction. Restore always requires runtime authorization.
#[derive(Debug, Clone)]
pub struct LifecycleRetentionCheckpoint {
    pub routing: LifecycleRoutingSnapshot,
    pub history_capacity: usize,
    pub completed: Vec<String>,
    pub epoch_floor: u64,
    pub cycle_floor: u64,
}

#[derive(Debug, Clone)]
pub struct LifecycleAggregate {
    pub symbols: Vec<String>,
    pub all_targets_observed: bool,
    pub all_terminal: bool,
}

impl CanonicalLifecycleRouter {
    pub fn set_history_capacity(&mut self, capacity: usize) -> Result<(), String> {
        if capacity == 0 || !self.orders.is_empty() || self.compacted {
            return Err("history policy must precede orders".into());
        }
        self.history_capacity = capacity;
        Ok(())
    }
    /// Caller must prove canonical terminal. Never evicts an uncompleted order.
    pub fn complete_order(&mut self, id: &str) -> Result<(), String> {
        if !self.orders.contains_key(id) {
            return Err("unknown lifecycle order".into());
        }
        if self.completed.iter().any(|v| v == id) {
            return Ok(());
        }

        self.completed.push_back(id.into());
        self.compacted = true;
        while self.completed.len() > self.history_capacity {
            let old = self.completed.pop_front().unwrap();
            self.orders.remove(&old);
            if let Some(cycle) = self.cycles.remove(&old) {
                self.cycle_floor = self.cycle_floor.max(cycle);
            }
            self.order_epochs.remove(&old);
        }
        self.prune_members();
        Ok(())
    }
    pub fn retention_checkpoint(&self) -> LifecycleRetentionCheckpoint {
        let mut routing = self.snapshot();
        routing.schema_version = 2;
        LifecycleRetentionCheckpoint {
            routing,
            history_capacity: self.history_capacity,
            completed: self.completed.iter().cloned().collect(),
            cycle_floor: self.cycle_floor,
            epoch_floor: self.epoch_floor,
        }
    }
    pub fn from_retention_checkpoint(
        mut checkpoint: LifecycleRetentionCheckpoint,
    ) -> Result<Self, String> {
        if checkpoint.routing.schema_version != 2
            || checkpoint.history_capacity == 0
            || checkpoint.completed.len() > checkpoint.history_capacity
            || checkpoint.completed.iter().collect::<BTreeSet<_>>().len()
                != checkpoint.completed.len()
            || checkpoint
                .completed
                .iter()
                .any(|id| !checkpoint.routing.orders.contains_key(id))
        {
            return Err("invalid lifecycle retention checkpoint".into());
        }
        checkpoint.routing.schema_version = 1;
        let mut owner = Self::from_snapshot(checkpoint.routing)?;
        owner.history_capacity = checkpoint.history_capacity;
        owner.cycle_floor = checkpoint.cycle_floor;
        owner.completed = checkpoint.completed.into();
        owner.epoch_floor = checkpoint.epoch_floor;

        owner.compacted = true;
        Ok(owner)
    }
    pub fn snapshot(&self) -> LifecycleRoutingSnapshot {
        LifecycleRoutingSnapshot {
            schema_version: if self.compacted { 2 } else { 1 },
            strategy_id: self.strategy_id.clone(),
            instruments: self.instruments.clone(),
            orders: self.orders.clone(),
            terminal: self.terminal.iter().cloned().collect(),
            account_block: self.account_block.clone(),
            active_symbols: self.active_symbols.iter().cloned().collect(),
            epochs: self.epochs.clone(),
            order_epochs: self.order_epochs.clone(),
            cycles: self.cycles.clone(),
            recovery_required: self.recovery_required,
        }
    }

    /// Validate the complete detached snapshot before constructing a fresh owner.
    /// Historical identities are retained, including retired memberships and orders.
    pub fn from_snapshot(snapshot: LifecycleRoutingSnapshot) -> Result<Self, String> {
        let invalid = || "invalid lifecycle routing snapshot".to_string();
        let symbols: BTreeSet<_> = snapshot.instruments.values().cloned().collect();
        let active: BTreeSet<_> = snapshot.active_symbols.iter().cloned().collect();
        let terminal: BTreeSet<_> = snapshot.terminal.iter().cloned().collect();
        if snapshot.schema_version != 1
            || snapshot.strategy_id.is_empty()
            || snapshot.instruments.is_empty()
            || snapshot
                .instruments
                .iter()
                .any(|(id, symbol)| id.is_empty() || symbol.is_empty())
            || symbols.len() != snapshot.instruments.len()
            || active.len() != snapshot.active_symbols.len()
            || terminal.len() != snapshot.terminal.len()
            || !active.is_subset(&symbols)
            || !terminal.is_subset(&symbols)
            || !symbols
                .difference(&active)
                .all(|symbol| terminal.contains(symbol))
            || snapshot.epochs.keys().cloned().collect::<BTreeSet<_>>() != symbols
            || snapshot.epochs.values().any(|epoch| *epoch == 0)
            || snapshot.orders.keys().collect::<BTreeSet<_>>() != snapshot.cycles.keys().collect()
            || snapshot.orders.keys().collect::<BTreeSet<_>>()
                != snapshot.order_epochs.keys().collect()
        {
            return Err(invalid());
        }
        for (id, (symbol, role)) in &snapshot.orders {
            if id.is_empty()
                || !symbols.contains(symbol)
                || !["ENTRY", "BID_ENTRY", "ASK_ENTRY", "FLATTEN"].contains(&role.as_str())
                || snapshot.cycles[id] == 0
                || snapshot.order_epochs[id] == 0
                || snapshot.order_epochs[id] > snapshot.epochs[symbol]
            {
                return Err(invalid());
            }
        }
        Ok(Self {
            strategy_id: snapshot.strategy_id,
            instruments: snapshot.instruments,
            active_symbols: active,
            terminal,
            orders: snapshot.orders,
            epochs: snapshot.epochs,
            order_epochs: snapshot.order_epochs,
            cycles: snapshot.cycles,
            account_block: snapshot.account_block,
            // Persisted permission never authorizes a new process after restart.
            recovery_required: true,
            history_capacity: 4096,
            completed: VecDeque::new(),
            epoch_floor: 0,
            cycle_floor: 0,
            compacted: false,
        })
    }

    /// The canonical caller must supply RuntimeUniverse recovery authorization.
    /// This does not clear sticky account blocks or reactivate retired members.
    pub fn allow_recovery(&mut self, runtime_recovery_allowed: bool) -> Result<(), String> {
        if !runtime_recovery_allowed {
            return Err("runtime recovery not allowed".into());
        }
        self.recovery_required = false;
        Ok(())
    }
    pub fn new(scope: Vec<(String, String)>, strategy_id: String) -> Result<Self, String> {
        let mut router = Self {
            strategy_id,
            instruments: BTreeMap::new(),
            active_symbols: BTreeSet::new(),
            epochs: BTreeMap::new(),
            order_epochs: BTreeMap::new(),
            orders: BTreeMap::new(),
            cycles: BTreeMap::new(),
            terminal: BTreeSet::new(),
            account_block: None,
            recovery_required: false,
            history_capacity: 4096,
            completed: VecDeque::new(),
            epoch_floor: 0,
            cycle_floor: 0,
            compacted: false,
        };
        if scope.is_empty() || router.strategy_id.is_empty() {
            return Err("empty lifecycle scope/strategy".into());
        }
        let mut symbols = BTreeSet::new();
        for (symbol, instrument) in scope {
            if symbol.is_empty()
                || instrument.is_empty()
                || !symbols.insert(symbol.clone())
                || router
                    .instruments
                    .insert(instrument, symbol.clone())
                    .is_some()
            {
                return Err("invalid or duplicate lifecycle scope".into());
            }
            router.active_symbols.insert(symbol.clone());
            router.epochs.insert(symbol, 1);
        }
        Ok(router)
    }

    pub fn register_instrument(
        &mut self,
        symbol: &str,
        instrument: &str,
        member_epoch: u64,
    ) -> Result<(), String> {
        if symbol.is_empty()
            || instrument.is_empty()
            || member_epoch == 0
            || member_epoch <= self.epoch_floor
            || self.active_symbols.contains(symbol)
            || self
                .epochs
                .get(symbol)
                .is_some_and(|epoch| member_epoch <= *epoch)
            || self
                .instruments
                .get(instrument)
                .is_some_and(|owner| owner != symbol)
            || self
                .instruments
                .iter()
                .any(|(id, owner)| owner == symbol && id != instrument)
        {
            return Err("invalid or duplicate dynamic lifecycle instrument".into());
        }
        self.instruments.insert(instrument.into(), symbol.into());
        self.active_symbols.insert(symbol.into());
        self.epochs.insert(symbol.into(), member_epoch);
        self.terminal.remove(symbol);
        Ok(())
    }

    /// Identity retirement only; the canonical caller owns clean/barrier/scope gates.
    pub fn retire_instrument(&mut self, symbol: &str) -> Result<(), String> {
        if !self.instruments.values().any(|value| value == symbol) {
            return Err("unknown lifecycle symbol".into());
        }
        self.active_symbols.remove(symbol);
        self.terminal.insert(symbol.into());
        self.prune_members();
        Ok(())
    }
    fn prune_members(&mut self) {
        let removable: Vec<_> = self
            .epochs
            .iter()
            .filter(|(symbol, _)| {
                !self.active_symbols.contains(*symbol)
                    && !self.orders.values().any(|(s, _)| s == *symbol)
            })
            .map(|(s, epoch)| (s.clone(), *epoch))
            .collect();
        let mut removable = removable;
        removable.sort_by_key(|(_, e)| *e);
        let remove_count = removable.len().saturating_sub(self.history_capacity);
        for (symbol, epoch) in removable.into_iter().take(remove_count) {
            self.epoch_floor = self.epoch_floor.max(epoch);
            self.epochs.remove(&symbol);
            self.terminal.remove(&symbol);
            self.instruments.retain(|_, s| s != &symbol);
            self.compacted = true;
        }
    }

    pub fn member_epoch(&self, symbol: &str) -> Result<u64, String> {
        self.epochs
            .get(symbol)
            .copied()
            .ok_or_else(|| "unknown lifecycle symbol".into())
    }
    pub fn block(&mut self, reason: String) {
        if self.account_block.is_none() {
            self.account_block = Some(reason);
        }
    }
    pub fn symbol(&mut self, instrument: &str) -> Result<String, String> {
        match self.instruments.get(instrument) {
            Some(symbol) => Ok(symbol.clone()),
            None => {
                let error = "unknown lifecycle instrument".to_string();
                self.block(error.clone());
                Err(error)
            }
        }
    }
    pub fn entry_allowed(&self, symbol: &str) -> bool {
        self.account_block.is_none()
            && !self.recovery_required
            && !self.terminal.contains(symbol)
            && self.active_symbols.contains(symbol)
    }
    pub fn register(&mut self, symbol: &str, client_id: &str, role: &str) -> Result<(), String> {
        self.register_cycle(symbol, client_id, role, 1)
    }
    /// Register a globally unique native OrderFactory ID (never reused, including
    /// after restart). Cycle is a binding for an existing order, not an issuance
    /// sequence: production may requote indefinitely within the same cycle.
    /// Compacted IDs stay unroutable; exact historical non-reuse is enforced by
    /// the native issuer, not a saturating or cross-symbol watermark.
    pub fn register_cycle(
        &mut self,
        symbol: &str,
        client_id: &str,
        role: &str,
        cycle: u64,
    ) -> Result<(), String> {
        if cycle == 0 {
            self.block("invalid lifecycle cycle".into());
            return Err("invalid lifecycle cycle".into());
        }
        if client_id.is_empty()
            || !["ENTRY", "BID_ENTRY", "ASK_ENTRY", "FLATTEN"].contains(&role)
            || !self.active_symbols.contains(symbol)
            || self.orders.contains_key(client_id)
        {
            let error = "invalid or conflicting lifecycle registration".to_string();
            self.block(error.clone());
            return Err(error);
        }
        if role != "FLATTEN" && !self.entry_allowed(symbol) {
            return Err("new entry blocked".into());
        }
        self.orders
            .insert(client_id.into(), (symbol.into(), role.into()));
        self.order_epochs
            .insert(client_id.into(), self.member_epoch(symbol)?);
        self.cycles.insert(client_id.into(), cycle);
        Ok(())
    }
    pub fn route(
        &mut self,
        instrument: &str,
        client_id: &str,
        strategy: &str,
    ) -> Result<(String, String), String> {
        let route = self.orders.get(client_id);
        if strategy != self.strategy_id
            || route.is_none()
            || self.instruments.get(instrument) != route.map(|(s, _)| s)
        {
            let error = "unowned or conflicting lifecycle event".to_string();
            self.block(error.clone());
            return Err(error);
        }
        let (symbol, role) = route.unwrap().clone();
        Ok((symbol, role))
    }
    pub fn route_identity(
        &mut self,
        instrument: &str,
        client_id: &str,
        strategy: &str,
    ) -> Result<(String, String, u64, u64), String> {
        let (symbol, role, cycle) = self.route_info(instrument, client_id, strategy)?;
        let epoch = self
            .order_epochs
            .get(client_id)
            .copied()
            .ok_or_else(|| "missing lifecycle membership identity".to_string())?;
        Ok((symbol, role, cycle, epoch))
    }

    pub fn finish_epoch(&mut self, symbol: &str, epoch: u64) -> Result<(), String> {
        if !self.active_symbols.contains(symbol) || self.member_epoch(symbol)? != epoch {
            return Err("stale lifecycle membership epoch".into());
        }
        self.terminal.insert(symbol.into());
        Ok(())
    }

    /// Legacy terminal operation is safe only for the initial membership.
    pub fn finish(&mut self, symbol: &str) -> Result<(), String> {
        if self.member_epoch(symbol)? != 1 {
            return Err("membership epoch required after readd".into());
        }
        self.finish_epoch(symbol, 1)
    }
    pub fn all_terminal(&self) -> bool {
        self.active_symbols
            .iter()
            .all(|symbol| self.terminal.contains(symbol))
    }

    pub fn route_info(
        &mut self,
        instrument: &str,
        client_id: &str,
        strategy: &str,
    ) -> Result<(String, String, u64), String> {
        let route = self.orders.get(client_id);
        if strategy != self.strategy_id
            || route.is_none()
            || self.instruments.get(instrument) != route.map(|(s, _)| s)
        {
            let error = "unowned or conflicting lifecycle event".to_string();
            self.block(error.clone());
            return Err(error);
        }
        let (symbol, role) = route.unwrap().clone();
        let cycle = *self
            .cycles
            .get(client_id)
            .ok_or_else(|| "missing lifecycle cycle identity".to_string())?;
        Ok((symbol, role, cycle))
    }

    pub fn aggregate_terminal(&self, facts: Vec<TerminalFact>) -> LifecycleAggregate {
        let symbols: Vec<String> = self.active_symbols.iter().cloned().collect();
        let expected: BTreeSet<String> = symbols.iter().cloned().collect();
        let observed: BTreeSet<String> = facts
            .iter()
            .map(|(symbol, _, _, _, _, _, _)| symbol.clone())
            .collect();
        let all_targets_observed = self.account_block.is_none()
            && facts.len() == symbols.len()
            && observed == expected
            && facts.iter().all(|(_, _, _, _, _, _, observed)| *observed);
        let all_terminal = all_targets_observed
            && facts
                .iter()
                .all(|(_, terminal, _, _, _, clean, _)| *terminal && *clean);
        LifecycleAggregate {
            symbols,
            all_targets_observed,
            all_terminal,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn order_epoch_survives_readd() {
        let mut r =
            CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
        r.register("A", "old", "ENTRY").unwrap();
        r.retire_instrument("A").unwrap();
        r.register_instrument("A", "I", 2).unwrap();
        r.register("A", "new", "ENTRY").unwrap();
        assert_eq!(r.order_epochs.get("old"), Some(&1));
        assert_eq!(r.order_epochs.get("new"), Some(&2));
    }

    #[test]
    fn identity_scope_and_sticky_block_preserve_cleanup() {
        assert!(CanonicalLifecycleRouter::new(vec![], "S".into()).is_err());
        assert!(CanonicalLifecycleRouter::new(
            vec![("A".into(), "I".into()), ("B".into(), "I".into())],
            "S".into()
        )
        .is_err());
        let mut router = CanonicalLifecycleRouter::new(
            vec![("A".into(), "I".into()), ("B".into(), "J".into())],
            "S".into(),
        )
        .unwrap();
        router.register("A", "entry", "ENTRY").unwrap();
        assert!(router.route("J", "entry", "S").is_err());
        let first_error = router.snapshot().account_block;
        router.block("later error".into());
        assert_eq!(router.snapshot().account_block, first_error);
        assert!(!router.entry_allowed("B"));
        router.register("A", "flat", "FLATTEN").unwrap();
        assert_eq!(
            router.route("I", "flat", "S").unwrap(),
            ("A".into(), "FLATTEN".into())
        );
        let mut snapshot = router.snapshot();
        snapshot.orders.clear();
        assert!(router.route("I", "entry", "S").is_ok());
    }
    #[test]
    fn terminal_scope_is_independent() {
        let mut router = CanonicalLifecycleRouter::new(
            vec![("A".into(), "I".into()), ("B".into(), "J".into())],
            "S".into(),
        )
        .unwrap();
        router.finish("A").unwrap();
        assert!(!router.entry_allowed("A"));
        assert!(router.entry_allowed("B"));
        assert!(!router.all_terminal());
        router.finish("B").unwrap();
        assert!(router.all_terminal());
    }

    #[test]
    fn dynamic_registration_preserves_identity_until_retirement() {
        let mut router =
            CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
        router.register_instrument("B", "J", 7).unwrap();
        assert_eq!(router.member_epoch("B").unwrap(), 7);
        assert!(router.entry_allowed("B"));
        router.register("B", "b-entry", "ENTRY").unwrap();
        assert!(router.retire_instrument("B").is_ok());
        assert_eq!(router.route("J", "b-entry", "S").unwrap().0, "B");
        assert!(!router.entry_allowed("B"));
        assert_eq!(router.member_epoch("B").unwrap(), 7);
    }

    #[test]
    fn snapshot_round_trip_preserves_cycles_and_requires_recovery() {
        let mut router =
            CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
        router.register_cycle("A", "old", "ENTRY", 9).unwrap();
        router.retire_instrument("A").unwrap();
        router.register_instrument("A", "I", 2).unwrap();
        router.register_cycle("A", "new", "FLATTEN", 11).unwrap();
        let snapshot = router.snapshot();
        assert_eq!(snapshot.cycles.get("old"), Some(&9));
        assert_eq!(snapshot.cycles.get("new"), Some(&11));

        let mut restored = CanonicalLifecycleRouter::from_snapshot(snapshot).unwrap();
        assert!(!restored.entry_allowed("A"));
        assert_eq!(restored.route_info("I", "old", "S").unwrap().2, 9);
        assert!(restored.register("A", "fresh", "ENTRY").is_err());
        restored.allow_recovery(true).unwrap();
        assert!(restored.entry_allowed("A"));
        assert!(restored.register("A", "fresh", "ENTRY").is_ok());
    }

    #[test]
    fn snapshot_restore_validates_atomically_and_keeps_removed_history() {
        let mut source =
            CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
        source.register("A", "old", "ENTRY").unwrap();
        source.retire_instrument("A").unwrap();
        let mut snapshot = source.snapshot();
        snapshot.cycles.insert("ghost".into(), 4);
        assert!(CanonicalLifecycleRouter::from_snapshot(snapshot).is_err());
        assert_eq!(source.route_info("I", "old", "S").unwrap().2, 1);

        let mut restored = CanonicalLifecycleRouter::from_snapshot(source.snapshot()).unwrap();
        assert!(restored.route("I", "old", "S").is_ok());
        assert!(!restored.entry_allowed("A"));
        assert!(restored.allow_recovery(true).is_ok());
        assert!(restored.register_instrument("A", "I", 1).is_err());
        assert!(restored.register_instrument("A", "I", 2).is_ok());
    }

    #[test]
    fn restored_old_epoch_callback_cannot_finish_current_membership() {
        let mut source =
            CanonicalLifecycleRouter::new(vec![("A".into(), "I".into())], "S".into()).unwrap();
        source.register("A", "old", "ENTRY").unwrap();
        source.retire_instrument("A").unwrap();
        source.register_instrument("A", "I", 2).unwrap();
        let mut restored = CanonicalLifecycleRouter::from_snapshot(source.snapshot()).unwrap();
        restored.allow_recovery(true).unwrap();
        assert!(restored.finish_epoch("A", 1).is_err());
        assert!(restored.entry_allowed("A"));
        restored.finish_epoch("A", 2).unwrap();
        assert!(!restored.entry_allowed("A"));
    }
}
