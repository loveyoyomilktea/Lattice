use lattice_lifecycle::flatten::{FlattenError, FlattenTracker};

#[test]
fn flatten_tracker_covers_multiple_partial_entry_fills_without_overflattening() {
    let mut tracker = FlattenTracker::new(0.001).unwrap();
    assert_eq!(tracker.record_entry_fill(0.0003).unwrap(), Some(0.0003));
    tracker.record_flatten_submit(0.0003).unwrap();
    tracker.record_flatten_fill(0.0003).unwrap();
    let second = tracker.record_entry_fill(0.0007).unwrap();
    assert!((second.unwrap() - 0.0007).abs() < 1e-12);
    tracker.record_flatten_submit(0.0007).unwrap();
    tracker.record_flatten_fill(0.0007).unwrap();
    assert!(tracker.is_flat());
}

#[test]
fn partial_entry_becomes_flat_after_entry_terminal_and_full_flatten() {
    let mut tracker = FlattenTracker::new(0.001).unwrap();
    assert_eq!(tracker.record_entry_fill(0.0008).unwrap(), Some(0.0008));
    tracker.record_flatten_submit(0.0008).unwrap();
    tracker.record_flatten_fill(0.0008).unwrap();
    assert!(!tracker.is_flat());
    tracker.finalize_entry().unwrap();
    assert!(tracker.is_flat());
}

#[test]
fn flatten_tracker_rejects_overfill() {
    let mut tracker = FlattenTracker::new(0.001).unwrap();
    assert_eq!(
        tracker.record_entry_fill(0.0011),
        Err(FlattenError::Overfill)
    );
}
