# Maker Stage2/3 native components

Status: LOCAL_COMPONENTS_PASS. Continuous canonical lifecycle and Hedge Mode live gate remain unaccepted.

Owners: `lattice_adapter::maker_quote_state::QuoteSlots` owns desired slots and command reservations; NT Cache/events own orders, positions and terminal facts. `lattice_adapter::maker_batch_risk::admit_batch` owns shared batch admission through existing native portfolio policy. PyO3 only marshals these owners.

Slot contract: `(symbol, side, level)` key, generation fence, globally unique active native ID, cancel-confirm-before-replacement, partial-fill retention, sticky unknown until authoritative reconciliation, irreversible shutdown drain. Global native-clock pacing uses rotating fair scheduling; command output remains key sorted.

Batch contract: independent buy-only/sell-only fill scenarios preserve full pending gross. Opposing pending candidates never restore same-side headroom. Candidates sorted by slot consume common snapshot headroom. CancelRequested reservations retain exposure. Identical reservation identities deduplicate; conflicting identities reject. Cache pending and explicit reservations MUST be partitioned by exact native ID before aggregation; aggregate rows cannot validate overlap. Floors omit candidates rather than increase budget.

Loaded API: `MakerQuoteSlots`; `live_portfolio_batch_admission(config, equity, rows, candidates, reservations, returns, timestamp_ms)`. All map numbers are decimal strings; reservations is a list; timestamp_ms integer. Reservation status strings: Pending / CancelRequested / ConfirmedTerminal.

Validation performed: quote-slot Rust14; batch Rust7; actual release binding10 tests plus7 subtests; cargo check/build lattice-py passed. Current Python full341 plus7 subtests passed during caller work (not final caller acceptance). Existing vendor warnings remain.

No continuous Testnet lifecycle result accompanies this component delivery. The repaired Stage1 Testnet sample remains NOT_EXERCISED; saved old exposure receipts retain original classification. No fills permit kappa fitting.
