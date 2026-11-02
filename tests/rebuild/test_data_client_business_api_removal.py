"""Guard the intentional removal of the application membership API.

These source-boundary checks do not establish native runtime correctness.
Native snapshot/replay and order lifecycle tests remain independent gates.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NT = ROOT / 'vendor' / 'nautilus-trader'


def test_data_client_trait_has_no_application_membership_api():
    source = (NT / 'crates/common/src/clients/data.rs').read_text()
    for name in ('DataMembershipPrepare', 'DataMembershipPrepared',
                 'DataMembershipFenceReceipt', 'begin_membership_prepare',
                 'begin_membership_fence', 'prepare_membership', 'fence_membership'):
        assert name not in source, f'application membership API remains: {name}'


def test_data_engine_adapter_uses_only_native_subscription_commands():
    source = (NT / 'crates/data/src/client.rs').read_text()
    production = source.split('#[cfg(test)]', 1)[0]
    assert 'begin_membership_prepare' not in production
    assert 'begin_membership_fence' not in production
    assert 'pub fn execute_subscribe' in production
    assert 'pub fn execute_unsubscribe' in production
