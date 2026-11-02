"""Source contracts for removing strategy membership from the native node.

These checks deliberately require no rebuilt extension. Runtime retirement safety
still needs the native suite after the coordinated native build.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "vendor/nautilus-trader/crates/live/src"


@pytest.mark.parametrize("relative", ["node/state.rs", "node/mod.rs", "python/node.rs"])
def test_node_has_no_business_membership_control(relative):
    source = (LIVE / relative).read_text()
    retired = (
        "request_membership_prepare", "request_membership_fence",
        "membership_operation_receipt", "membership_scope_rebind_version",
        "MembershipCommand", "MembershipCompletion", "TrustedMembership",
        "membership_tasks", "membership_operations", "membership_commands",
        "trusted_memberships", "reserve_membership_epoch",
        "begin_membership_prepare", "begin_membership_fence",
    )
    assert not [name for name in retired if name in source]


def test_retirement_uses_execution_facts_without_data_membership_approval():
    source = (LIVE / "node/mod.rs").read_text()
    retirement = source.split("fn start_retirement_query(", 1)[1].split(
        "fn start_entry_preflight_refresh(", 1
    )[0]
    for obsolete in (
        "trusted_membership_fence", "require_retirement_callback_barriers",
        "membership_epochs", "subscription_barrier",
    ):
        assert obsolete not in retirement
    for required in (
        "generate_mass_status_for_instruments", "retire_instrument_owned",
        "validate_retirement_receipt", "is_consumed()", "is_current()",
        'r["clean"] == true', 'r["coverage_complete"] == true',
        'r["reports_complete"] == true', 'r["native_query_source"]',
        "activity_stable", "retirement_pending_work", "orders_open_refs",
        "orders_inflight_refs", "positions_open_refs", "with_execution_ingress",
        "publish_retirement", "expires_at.is_some_and",
    ):
        assert required in retirement
    assert '.unwrap_or(true)' not in retirement


def test_market_data_does_not_invalidate_execution_retirement():
    source = (LIVE / "node/mod.rs").read_text()
    data_lane = source.split("TimerOrData::Data(evt) => {", 1)[1].split(
        "AsyncRunner::handle_data_event(evt);", 1
    )[0]
    assert "record_target_activity" not in data_lane
    assert "record_owner_activity" not in data_lane
    command_lane = source.split("Some(cmd) = data_cmd_rx.recv() => {", 1)[1].split(
        "AsyncRunner::handle_data_command(cmd);", 1
    )[0]
    assert "record_owner_activity" not in command_lane
    # Execution ingress and command activity still invalidate real order/position proof.
    assert "fn retirement_query_applies_without_data_membership_receipt" in source


def test_retirement_entry_rejects_multi_target_scope_changes():
    source = (LIVE / "node/state.rs").read_text()
    entry = source.split("pub fn request_reconciliation_scope_retirement(", 1)[1].split(
        "/// Returns a detached retirement status", 1
    )[0]
    assert "targets.len() != 1" in entry


def test_retirement_keeps_owner_publication_guards():
    source = (LIVE / "node/state.rs").read_text()
    publication = source.split("fn publish_retirement(", 1)[1].split(
        "pub fn reconciliation_scope_snapshot", 1
    )[0]
    for guard in (
        "self.publication.lock()", "self.reconciliation_scope.lock()",
        "self.target_activity.lock()", "self.retirements.lock()",
        "scope.session != command.session", "scope.version != command.scope_version",
        "self.should_stop()", "!self.is_running()", "!proof_valid()",
        "RetirementStatus::Querying", "command.activity_revisions.get(id)",
    ):
        assert guard in publication
