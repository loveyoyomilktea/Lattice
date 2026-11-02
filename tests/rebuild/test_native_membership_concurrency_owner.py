from pathlib import Path


def test_binance_data_client_does_not_own_business_membership():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    for retired in (
        'fn begin_membership_prepare(', 'fn begin_membership_fence(',
        'struct NativeMembership', 'struct PendingMembership',
        'membership_session', 'memberships_prepared', 'memberships_pending',
        'membership_gate', 'fn membership_acks(', 'fn membership_stream_plan(',
        'pub fn start_callback_generation(', 'pub fn fence_callback_generation(',
        'pub fn require_callback_barrier(', 'callback_receipt_baselines',
        'membership_epoch',
    ):
        assert retired not in source, f'business membership remains in adapter: {retired}'


def test_book_sync_epoch_is_independent_of_callback_membership_generation():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    depth = source[source.index('BinanceFuturesWsStreamsMessage::DepthUpdate(ref depth_msg)'):source.index('BinanceFuturesWsStreamsMessage::MarkPrice(ref mark_msg)')]
    assert 'membership_epoch: buffer.epoch' not in depth
    assert 'data_sender.is_current(instrument_id)' in depth
    assert depth.index('data_sender.is_current(instrument_id)') < depth.index('buffer.updates.push_back(')
    assert 'membership_epoch: epoch' not in source
    assert 'SnapshotReady' not in source
    assert 'snapshot_ready' not in source


def test_catalogue_refresh_preserves_native_metadata_serialization():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    refresh = source[source.index('async fn refresh_instrument_catalogue('):source.index('fn custom_liquidation_instrument_id(')]
    assert refresh.index('metadata_generation.lock().await') < refresh.index('request_symbol_statuses()')


def test_live_node_preserves_native_operation_gates_after_membership_removal():
    source = Path('vendor/nautilus-trader/crates/live/src/node/mod.rs').read_text()
    owners = (
        'protection_task', 'entry_preflight_task', 'retirement_task',
        'open_order_report_task', 'targeted_order_report_task', 'position_report_task',
    )
    for action in (
        'self.apply_scope_commands();',
        '&& let Some(command) = self.handle.next_retirement_command()',
        '&& let Some(id) = self.handle.entry_refresh_request()',
    ):
        end = source.index(action)
        start = source.rfind('            if ', 0, end)
        gate = source[start:end]
        for owner in owners:
            assert f'{owner}.is_none()' in gate, f'{action} lost {owner} exclusion'
