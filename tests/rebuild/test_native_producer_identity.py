from pathlib import Path

NT = Path(__file__).resolve().parents[2] / 'vendor' / 'nautilus-trader'


def test_callback_identity_is_native_producer_generation():
    source = (NT / 'crates/common/src/messages/mod.rs').read_text()
    identity = source.split('pub struct DataEventGeneration {', 1)[1].split('}', 1)[0]
    assert 'pub producer_generation: u64' in identity
    assert 'membership_epoch' not in identity


def test_fifo_markers_keep_the_existing_producer_lock():
    source = (NT / 'crates/common/src/live/runner.rs').read_text()
    assert 'pub fn checkpoint(' in source
    assert 'pub fn fence(' in source
    assert 'let sender = self.sender.lock();' in source
    assert 'let mut sender = self.sender.lock();' in source
