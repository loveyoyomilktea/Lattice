from scripts.local_paper_supervisor import summarize_run_metrics, validate_child_receipt
from scripts.nt_rc4_formal_testnet_multisymbol import cleanup_scope, order_matches_scope


def test_validate_child_receipt_rejects_any_venue_or_order_activity():
    assert validate_child_receipt({"venue_connected": False, "orders_submitted": 0}) is True
    assert validate_child_receipt({"venue_connected": True, "orders_submitted": 0}) is False
    assert validate_child_receipt({"venue_connected": False, "orders_submitted": 1}) is False


def test_summarize_run_metrics_reports_latency_and_failures():
    result = summarize_run_metrics([
        {"returncode": 0, "elapsed_seconds": 1.0, "callback_latency_p50_seconds": 0.01, "callback_latency_p99_seconds": 0.02, "rss_max_bytes": 1000, "reconnect_recoveries": 1, "reconciliation_failures": 0},
        {"returncode": 0, "elapsed_seconds": 3.0, "callback_latency_p50_seconds": 0.03, "callback_latency_p99_seconds": 0.04, "rss_max_bytes": 2000, "reconnect_recoveries": 1, "reconciliation_failures": 0},
        {"returncode": 1, "elapsed_seconds": 5.0, "callback_latency_p50_seconds": 0.05, "callback_latency_p99_seconds": 0.06, "rss_max_bytes": 3000, "reconnect_recoveries": 0, "reconciliation_failures": 1},
    ])
    assert result["completed_runs"] == 2
    assert result["failed_runs"] == 1
    assert result["latency_min_seconds"] == 1.0
    assert result["latency_max_seconds"] == 5.0
    assert result["latency_p50_seconds"] == 3.0
    assert result["callback_latency_p50_seconds"] == 0.03
    assert result["callback_latency_p99_seconds"] == 0.06
    assert result["rss_max_bytes"] == 3000
    assert result["reconnect_recoveries"] == 2
    assert result["reconciliation_failures"] == 1


def test_order_scope_requires_both_lifecycle_and_owner_token():
    assert order_matches_scope({"clientOrderId": "lc-abc-owner-1"}, "abc", "owner")
    assert not order_matches_scope({"clientOrderId": "lc-abc-other-1"}, "abc", "owner")
    assert not order_matches_scope({"clientOrderId": "lc-abcd-owner-1"}, "abc", "owner")
    assert not order_matches_scope({"clientOrderId": ""}, "abc", "owner")


def test_cleanup_scope_is_fail_closed_without_receipt_or_lease():
    assert cleanup_scope("life", "owner", None)["remote_terminal_clean"] is False
    assert cleanup_scope("", "owner", {"lifecycle_id": "life"})["remote_terminal_clean"] is False
