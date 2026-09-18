use crate::remote::{
    reconcile_with_mode, PositionMode, ReconciliationError, ReconciliationResult, RemoteOrder,
    RemotePosition,
};
use crate::restart::{decode_snapshot, encode_snapshot};
use crate::{restore_owned_order_snapshots, LifecycleError, ManagedOrderSnapshot};
use std::fs::{self, File, OpenOptions};
use std::io::{self, Write};
use std::path::{Path, PathBuf};

#[derive(Debug)]
pub enum SnapshotPersistenceError {
    Io(io::Error),
    Snapshot(LifecycleError),
    Reconciliation(ReconciliationError),
}

impl From<io::Error> for SnapshotPersistenceError {
    fn from(error: io::Error) -> Self {
        Self::Io(error)
    }
}

impl From<LifecycleError> for SnapshotPersistenceError {
    fn from(error: LifecycleError) -> Self {
        Self::Snapshot(error)
    }
}

impl From<ReconciliationError> for SnapshotPersistenceError {
    fn from(error: ReconciliationError) -> Self {
        Self::Reconciliation(error)
    }
}

#[derive(Debug)]
pub struct RuntimeRestore {
    pub orders: Vec<crate::ManagedOrder>,
    pub reconciliation: ReconciliationResult,
}

/// Restore persisted orders and reconcile them against one remote snapshot.
///
/// Reconciliation is performed before returning an order-enabled runtime
/// result. A foreign order or nonzero remote position therefore leaves the
/// caller with a closed (`ready == false`) result.
pub fn restore_and_reconcile(
    owner_token: &str,
    path: impl AsRef<Path>,
    remote_orders: &[RemoteOrder],
    remote_positions: &[RemotePosition],
) -> Result<RuntimeRestore, SnapshotPersistenceError> {
    restore_and_reconcile_with_mode(
        owner_token,
        path,
        PositionMode::Netting,
        PositionMode::Netting,
        remote_orders,
        remote_positions,
    )
}

pub fn restore_and_reconcile_with_mode(
    owner_token: &str,
    path: impl AsRef<Path>,
    expected_mode: PositionMode,
    actual_mode: PositionMode,
    remote_orders: &[RemoteOrder],
    remote_positions: &[RemotePosition],
) -> Result<RuntimeRestore, SnapshotPersistenceError> {
    let orders = restore_owned_snapshot_file(owner_token, path)?;
    let reconciliation = reconcile_with_mode(
        owner_token,
        expected_mode,
        actual_mode,
        remote_orders,
        remote_positions,
    )?;
    Ok(RuntimeRestore {
        orders,
        reconciliation,
    })
}

/// Persist one snapshot with a same-directory temporary file and atomic rename.
///
/// The target is replaced only after the complete encoded payload has been
/// written and synced. A crash before rename therefore leaves the previous
/// committed snapshot intact (or no target if this is the first write).
pub fn write_snapshot_atomic(
    path: impl AsRef<Path>,
    snapshot: &ManagedOrderSnapshot,
) -> Result<(), SnapshotPersistenceError> {
    let path = path.as_ref();
    let parent = path.parent().unwrap_or_else(|| Path::new("."));
    fs::create_dir_all(parent)?;
    let temp = temp_path(path);
    let encoded = encode_snapshot(snapshot)?;

    let result = (|| -> Result<(), SnapshotPersistenceError> {
        let mut file = OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(&temp)?;
        file.write_all(encoded.as_bytes())?;
        file.write_all(b"\n")?;
        file.sync_all()?;
        drop(file);
        fs::rename(&temp, path)?;
        sync_directory(parent)?;
        Ok(())
    })();

    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}

/// Load only the last committed target. An orphaned `.tmp` is never adopted.
pub fn read_snapshot(
    path: impl AsRef<Path>,
) -> Result<ManagedOrderSnapshot, SnapshotPersistenceError> {
    let encoded = fs::read_to_string(path)?;
    let encoded = encoded.trim_end_matches(['\r', '\n']);
    Ok(decode_snapshot(encoded)?)
}

/// Restore owned lifecycle state from the committed snapshot file.
///
/// Decoding and ownership validation happen before the batch is returned, so a
/// malformed or foreign record cannot produce a partially restored result.
pub fn restore_owned_snapshot_file(
    owner_token: &str,
    path: impl AsRef<Path>,
) -> Result<Vec<crate::ManagedOrder>, SnapshotPersistenceError> {
    let encoded = fs::read_to_string(path)?;
    let snapshots: Result<Vec<_>, _> = encoded
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(|line| decode_snapshot(line.trim()).map_err(SnapshotPersistenceError::from))
        .collect();
    let snapshots = snapshots?;
    if snapshots.is_empty() {
        return Err(SnapshotPersistenceError::Snapshot(
            LifecycleError::SnapshotMalformed,
        ));
    }
    Ok(restore_owned_order_snapshots(owner_token, snapshots)?)
}

/// Return the crash-recovery sidecar path used by the atomic writer.
pub fn temporary_snapshot_path(path: impl AsRef<Path>) -> PathBuf {
    temp_path(path.as_ref())
}

fn temp_path(path: &Path) -> PathBuf {
    let mut value = path.as_os_str().to_owned();
    value.push(".tmp");
    PathBuf::from(value)
}

fn sync_directory(path: &Path) -> io::Result<()> {
    let directory = File::open(path)?;
    directory.sync_all()
}
