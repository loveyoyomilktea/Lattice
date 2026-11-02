"""Source-wiring guards; not venue or transport runtime evidence."""
from pathlib import Path

HTTP = Path(__file__).resolve().parents[1] / 'vendor/nautilus-trader/crates/adapters/binance/src/futures/http'


def test_provider_quota_is_bounded_and_after_reserved_admission():
    source = (HTTP / 'client.rs').read_text()
    for name, end in [('async fn batch_request_method', 'async fn request<P, T>'),
                      ('async fn request<P, T>', 'fn request_class')]:
        body = source[source.index(name):source.index(end, source.index(name) + len(name))]
        assert body.index('.admit_request') < body.index('.await_rate_limit_costs')
        assert body.index('.await_rate_limit_costs') < body.index('.request_with_costs(')
        assert 'Duration::from_millis(1)' in body
        assert 'Self::commit_transport(&mut shared_transport)' in body
    assert source.count('Duration::from_millis(1)') == 2


def test_real_provider_response_latches_before_shared_persistence():
    source = (HTTP / 'client.rs').read_text()
    body = source[source.index('fn finish_request('):source.index('fn retry_after_ms')]
    assert body.index('budget.provider_429') < body.index('shared_response_observed(')
    assert body.index('budget.provider_418') < body.index('shared_response_observed(')


def test_scope_hash_and_durable_interruption_marker_are_wired():
    source = (HTTP / 'client.rs').read_text()
    assert 'digest::SHA256, format!("{scope:?}").as_bytes()' in source
    assert source.count('let mut shared_transport = self.shared_transport()?') == 2
    transport = (HTTP / 'shared_transport.rs').read_text()
    assert '.transport.pending' in transport
    assert 'create_new(true)' in transport
    assert 'file.sync_all()' in transport
