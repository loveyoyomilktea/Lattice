import pytest

from scripts.production_guard import ProductionGuardError, validate_production_readiness
from scripts.production_ops_gates import (
    ContractGateError,
    validate_canary_contract,
    validate_least_privilege_contract,
    validate_metrics_contract,
    validate_release_artifact_contract,
    validate_rollback_contract,
)


def local_metrics(**overrides):
    value = {
        "status": "PASS_LOCAL_SUPERVISED_PAPER_RESTART_RECEIPT_ONLY",
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "completed_runs": 3,
        "failed_runs": 0,
        "callback_latency_p50_seconds": 0.01,
        "callback_latency_p99_seconds": 0.02,
        "rss_max_bytes": 1000,
        "reconnect_recoveries": 2,
        "reconciliation_failures": 0,
    }
    value.update(overrides)
    return value


def canary(**overrides):
    value = {
        "mode": "READ_ONLY",
        "universe": ["BTCUSDT"],
        "risk_budget": 10.0,
        "post_only": True,
        "reduce_only_flatten_exception": True,
        "manual_approval": True,
        "rollback_receipt": "rollback-001",
    }
    value.update(overrides)
    return value


def test_metrics_contract_requires_local_safe_metrics_and_zero_failures():
    assert validate_metrics_contract(local_metrics())["valid"] is True
    with pytest.raises(ContractGateError, match="reconciliation"):
        validate_metrics_contract(local_metrics(reconciliation_failures=1))


def test_metrics_contract_rejects_non_finite_or_boolean_numbers():
    with pytest.raises(ContractGateError, match="latency"):
        validate_metrics_contract(local_metrics(callback_latency_p99_seconds=float("nan")))
    with pytest.raises(ContractGateError, match="rss"):
        validate_metrics_contract(local_metrics(rss_max_bytes=True))


def test_rollback_contract_requires_distinct_verified_release_and_previous_release(tmp_path):
    current = tmp_path / "releases" / "current"
    previous = tmp_path / "releases" / "previous"
    current.mkdir(parents=True)
    previous.mkdir()
    receipt = tmp_path / "rollback.receipt"
    receipt.write_text("ROLLBACK_APPROVED\n")
    result = validate_rollback_contract({
        "current_release": str(current),
        "previous_release": str(previous),
        "rollback_receipt": str(receipt),
        "receipt_marker": "ROLLBACK_APPROVED",
    })
    assert result["valid"] is True
    with pytest.raises(ContractGateError, match="distinct"):
        validate_rollback_contract({"current_release": str(current), "previous_release": str(current), "rollback_receipt": str(receipt), "receipt_marker": "ROLLBACK_APPROVED"})


def test_rollback_contract_rejects_symlinked_receipt(tmp_path):
    target = tmp_path / "target"
    target.write_text("ROLLBACK_APPROVED\n")
    link = tmp_path / "rollback.receipt"
    link.symlink_to(target)
    with pytest.raises(ContractGateError, match="regular"):
        validate_rollback_contract({"current_release": str(tmp_path), "previous_release": str(tmp_path / "old"), "rollback_receipt": str(link), "receipt_marker": "ROLLBACK_APPROVED"})


def test_least_privilege_contract_requires_no_transfer_and_explicit_disable():
    contract = {
        "account_namespace": "PROD-A",
        "key_id": "prod-market-maker-key",
        "permissions": ["read", "trade"],
        "withdrawals_disabled": True,
        "credential_path": "/run/secrets/prod.env",
    }
    assert validate_least_privilege_contract(contract)["valid"] is True
    with pytest.raises(ContractGateError, match="withdrawals"):
        validate_least_privilege_contract({**contract, "withdrawals_disabled": False})
    with pytest.raises(ContractGateError, match="forbidden"):
        validate_least_privilege_contract({**contract, "permissions": ["read", "trade", "withdraw"]})


def test_release_artifact_contract_requires_pinned_local_inputs(tmp_path):
    artifact = tmp_path / "release.bin"
    lockfile = tmp_path / "Cargo.lock"
    artifact.write_bytes(b"local-release")
    lockfile.write_text("pinned\n")
    contract = {
        "revision": "local-test-revision",
        "artifact_sha256": "a" * 64,
        "artifact_path": str(artifact),
        "lockfile_path": str(lockfile),
        "clean_worktree": True,
        "credentials_embedded": False,
    }
    assert validate_release_artifact_contract(contract)["valid"] is True
    with pytest.raises(ContractGateError, match="SHA-256"):
        validate_release_artifact_contract({**contract, "artifact_sha256": "not-a-hash"})
    with pytest.raises(ContractGateError, match="clean worktree"):
        validate_release_artifact_contract({**contract, "clean_worktree": False})


def test_canary_contract_requires_read_only_restricted_and_manual_rollback_controls():
    result = validate_canary_contract(canary())
    assert result["valid"] is True
    with pytest.raises(ContractGateError, match="read-only"):
        validate_canary_contract(canary(mode="TRADING"))
    with pytest.raises(ContractGateError, match="universe"):
        validate_canary_contract(canary(universe=[]))
    with pytest.raises(ContractGateError, match="approval"):
        validate_canary_contract(canary(manual_approval=False))


def test_production_readiness_aggregates_all_local_gates_and_never_claims_ready(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    (control / "KILL_SWITCH_CLEAR").write_text("CLEAR\n")
    current = tmp_path / "current"
    previous = tmp_path / "previous"
    current.mkdir(); previous.mkdir()
    rollback = tmp_path / "rollback.receipt"
    rollback.write_text("ROLLBACK_APPROVED\n")
    config = {
        "environment": "PRODUCTION", "production_enabled": True, "canary": True,
        "api_account": "PROD-A",
        "testnet_account": "TESTNET-A", "production_account": "PROD-A",
        "testnet_credentials": "testnet.env", "production_credentials": "prod.env",
        "testnet_base_url": "https://testnet.example", "production_base_url": "https://prod.example",
    }
    result = validate_production_readiness(config, control, local_metrics(), canary(), {
        "current_release": str(current), "previous_release": str(previous),
        "rollback_receipt": str(rollback), "receipt_marker": "ROLLBACK_APPROVED",
    })
    assert result["allowed"] is True
    assert result["production_readiness"] == "NOT_READY"
    assert result["venue_connected"] is False
    assert result["orders_submitted"] == 0


def test_production_readiness_fails_closed_when_any_local_gate_fails(tmp_path):
    config = {
        "environment": "PRODUCTION", "production_enabled": True, "canary": True, "api_account": "PROD-A",
        "testnet_account": "TESTNET-A", "production_account": "PROD-A",
        "testnet_credentials": "testnet.env", "production_credentials": "prod.env",
        "testnet_base_url": "https://testnet.example", "production_base_url": "https://prod.example",
    }
    (tmp_path / "KILL_SWITCH_CLEAR").write_text("CLEAR\n")
    with pytest.raises(ProductionGuardError, match="metrics"):
        validate_production_readiness(config, tmp_path, local_metrics(reconciliation_failures=1), canary(), {})
