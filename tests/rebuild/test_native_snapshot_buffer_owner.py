from pathlib import Path


def test_snapshot_buffer_rcu_stores_shared_per_instrument_buffer_handle():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    assert 'type SharedBookBuffer = Arc<parking_lot::Mutex<BookBuffer>>;' in source
    assert 'book_buffers: Arc<AtomicMap<InstrumentId, SharedBookBuffer>>' in source
    assert 'shared.lock()' in source
    hot_path = source[source.index('BinanceFuturesWsStreamsMessage::DepthUpdate(ref depth_msg)'):source.index('BinanceFuturesWsStreamsMessage::MarkPrice(ref mark_msg)')]
    assert 'book_buffers.rcu' not in hot_path
    assert 'let mut buffer = shared.lock();' in hot_path
    assert 'buffer.updates.push' in hot_path
    assert 'trim_buffered_depth_updates(&mut buffer.updates)' in hot_path


def test_snapshot_buffer_replay_takes_updates_under_lock_before_sending():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    assert 'taken.append(&mut buffer.updates)' in source
    assert 'snapshot replay' in source.lower()
