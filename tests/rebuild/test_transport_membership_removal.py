"""Source contracts for transport retirement without rebuilding the native extension."""
from pathlib import Path

import pytest

STREAMS = (
    Path(__file__).resolve().parents[2]
    / "vendor/nautilus-trader/crates/adapters/binance/src/futures/websocket/streams"
)


@pytest.mark.parametrize("filename", ["client.rs", "handler.rs", "outcome.rs"])
def test_transport_has_no_business_membership_command_or_receipt_store(filename):
    source = (STREAMS / filename).read_text()
    for retired in (
        "membership_command", "wait_membership", "membership_connections_current",
        "MembershipCommand", "membership_tx", "membership_rx", "membership_entries",
        "membership_snapshot", "bind_memberships", "verified_coverage",
        "acknowledged_for", "drained_for", "memberships:",
    ):
        assert retired not in source, f"{filename} retains business transport closure: {retired}"


def test_native_ack_receipts_and_fifo_consumption_survive():
    outcome = (STREAMS / "outcome.rs").read_text()
    handler = (STREAMS / "handler.rs").read_text()
    client = (STREAMS / "client.rs").read_text()
    for retained in (
        "pub connection_epoch: u64", "pub ack_sequence: Option<u64>",
        "consumed_sequence: Option<u64>", "fn consume_ack(",
        "e.ack_sequence == Some(sequence)", "entry.consumed_sequence = Some(sequence)",
        "pub fn begin(", "pub fn resolve(", "pub fn invalidate_epoch(",
        "pub fn snapshot(", "self.entries.len() == 256",
    ):
        assert retained in outcome
    assert ".begin(request_id, self.connection_epoch, true, streams.clone())" in handler
    assert ".begin(request_id, self.connection_epoch, false, streams.clone())" in handler
    assert "tx.send(OwnedWsMessage::Ack {" in handler
    assert client.count(".consume_ack(request_id, connection_epoch, sequence)") == 2


def test_owned_ingress_epoch_and_execution_barrier_survive():
    client = (STREAMS / "client.rs").read_text()
    handler = (STREAMS / "handler.rs").read_text()
    outcome = (STREAMS / "outcome.rs").read_text()
    for retained in (
        "connect_lock: Arc<tokio::sync::Mutex<()>>",
        "struct ConnectionSlots(Mutex<Vec<ConnectionSlot>>)",
        "let execution_guard = execution_ingress.lock();",
        "let mut binding = binding.lock();", "binding.owner = owner.lock().clone();",
        "binding.capture(reader_epoch, data)", "ingress_tx.send(frame)",
        "fn bind_callback_owner(&self, owner: ProducerRegistry)", "*self.ingress_owner.lock() = Some(owner);",
        "fn fence_user_ingress(", "fn fence_execution_after_user(",
        "epoch.load(Ordering::Acquire) == captured",
    ):
        assert retained in client
    assert "if reader_epoch < self.reader_epoch" in outcome
    assert "if frame.connection_epoch < self.connection_epoch" in handler
    assert "BinanceFuturesWsStreamsCommand::FenceUserIngress(ack)" in handler
    assert "OwnedWsMessage::UserIngressBarrier(ack)" in handler
