from pathlib import Path


SOURCE = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs')


def test_business_membership_deadline_waits_are_retired():
    text = SOURCE.read_text()
    for retired in (
        'fn begin_membership_prepare(', 'fn begin_membership_fence(',
        'membership preparation deadline expired', 'membership fencing deadline expired',
        '"snapshot_consume"', '"snapshot_bridge"', '"subscription_ack"',
        '.wait_membership(', 'snapshot_ready',
    ):
        assert retired not in text, f'business membership wait remains: {retired}'


def test_native_snapshot_retries_remain_bounded_and_backed_off():
    text = SOURCE.read_text()
    assert 'const MAX_SNAPSHOT_RETRIES: u32 = 5;' in text
    assert 'const SNAPSHOT_RETRY_BACKOFF_BASE_MS: u64 = 250;' in text
    assert 'const SNAPSHOT_RETRY_BACKOFF_CAP_MS: u64 = 3_000;' in text
    rebuild = text.split('async fn fetch_and_emit_snapshot_inner(', 1)[1].split('\nfn diff_and_emit_statuses(', 1)[0]
    # Both snapshot-gap branches, continuity-break, and HTTP-failure retain the native budget.
    assert rebuild.count('if retry_count < MAX_SNAPSHOT_RETRIES') == 4
    assert rebuild.count('tokio::time::sleep(futures_snapshot_retry_backoff(retry_count))') == 4
    assert rebuild.count('retry_count + 1,') == 8
    assert 'remove_book_buffer(&buffers, instrument_id, epoch);' in rebuild
    backoff = text.split('fn futures_snapshot_retry_backoff(', 1)[1].split('\nfn parse_order_book_snapshot(', 1)[0]
    assert '.saturating_mul(multiplier)' in backoff
    assert '.min(SNAPSHOT_RETRY_BACKOFF_CAP_MS)' in backoff
    # Venue-independent metadata deadlines are still enforced.
    refresh = text.split('pub async fn refresh_metadata(', 1)[1].split('pub fn subscription_receipts(', 1)[0]
    assert 'tokio::time::timeout(' in refresh
    assert 'Binance Futures metadata refresh timed out' in refresh
