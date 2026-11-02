from pathlib import Path


def test_original_runner_has_no_business_membership_queue_or_wait():
    source = Path('vendor/nautilus-trader/crates/live/src/node/mod.rs').read_text()
    assert 'Membership owner progress: data_queue=' not in source
    assert 'membership_tasks' not in source
    assert 'TimerOrData::Data(evt)' in source
    assert 'AsyncRunner::handle_data_event(evt);' in source
