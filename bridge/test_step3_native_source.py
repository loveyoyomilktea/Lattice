"""Offline source contracts, not Rust execution or loaded-runtime evidence."""
from pathlib import Path
import unittest
ROOT = Path(__file__).resolve().parents[1] / 'vendor/nautilus-trader/crates'

class SnapshotOwnerContract(unittest.TestCase):
    def test_prepare_waits_for_snapshot_owner_consumption(self):
        source = (ROOT / 'adapters/binance/src/futures/data.rs').read_text()
        prepare = source.split('fn begin_membership_prepare(', 1)[1].split('fn begin_membership_fence(', 1)[0]
        self.assertIn('snapshot_ready', prepare)
        self.assertIn('is_consumed()', prepare)
        self.assertLess(prepare.index('is_consumed()'), prepare.index('let prepared = DataMembershipPrepared'))

    def test_snapshot_failure_and_replacement_cannot_publish_readiness(self):
        source = (ROOT / 'adapters/binance/src/futures/data.rs').read_text()
        snapshot = source.split('async fn fetch_and_emit_snapshot_inner(', 1)[1].split('fn diff_and_emit_statuses(', 1)[0]
        self.assertIn('if stale {\n                            return;', snapshot)
        self.assertIn('log::error!("Failed to send snapshot: {e:?}");\n                    return;', snapshot)
        self.assertLess(snapshot.index('if let Some(ready) = snapshot_ready'), snapshot.index('OrderBook snapshot rebuild for {instrument_id} completed'))
        self.assertIn('sender.checkpoint(generation)', snapshot)
        prepare = source.split('fn begin_membership_prepare(', 1)[1].split('fn begin_membership_fence(', 1)[0]
        self.assertIn('receipt.generation() == generation', prepare)
        self.assertIn('ws.membership_connections_current(&market)', prepare)

    def test_snapshot_checkpoint_is_non_fencing_and_generation_bound(self):
        source = (ROOT / 'adapters/binance/src/futures/producer.rs').read_text()
        self.assertIn('fn checkpoint(', source)
        method = source.split('fn checkpoint(', 1)[1].split('pub(super) fn fence_after_unsubscribe', 1)[0]
        self.assertIn('entry.0 != generation.membership_epoch', method)
        self.assertNotIn('entry.2 = true', method)

if __name__ == '__main__':
    unittest.main()
