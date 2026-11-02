from pathlib import Path


def test_native_l2_attachment_reuses_existing_membership_book_owner():
    source = Path('vendor/nautilus-trader/crates/adapters/binance/src/futures/data.rs').read_text()
    body = source.split('fn subscribe_book_deltas(', 1)[1].split('fn unsubscribe_book_deltas(', 1)[0]
    assert 'existing_depth' in body
    assert 'conflicting existing native L2 depth' in body
