from pathlib import Path

import pytest

from scripts.production_guard import ProductionGuardError, validate_runtime_config, validate_account_isolation


def test_production_requires_explicit_arm_and_kill_switch_clearance(tmp_path):
    with pytest.raises(ProductionGuardError, match="environment"):
        validate_runtime_config({"environment": "TESTNET", "production_enabled": True}, tmp_path)
    with pytest.raises(ProductionGuardError, match="kill switch"):
        validate_runtime_config({"environment": "PRODUCTION", "production_enabled": True, "canary": True, "api_account": "PROD-A"}, tmp_path)


def test_production_guard_accepts_explicitly_armed_canary_only(tmp_path):
    (tmp_path / "KILL_SWITCH_CLEAR").write_text("CLEAR\n")
    config = {"environment": "PRODUCTION", "production_enabled": True, "canary": True, "api_account": "PROD-A"}
    result = validate_runtime_config(config, tmp_path)
    assert result["allowed"] is True
    assert result["canary"] is True
    assert result["normal_order_policy"] == "post_only_maker_only"


def test_non_canary_production_is_rejected(tmp_path):
    (tmp_path / "KILL_SWITCH_CLEAR").write_text("CLEAR\n")
    with pytest.raises(ProductionGuardError, match="canary"):
        validate_runtime_config({"environment": "PRODUCTION", "production_enabled": True, "canary": False}, tmp_path)



def test_account_isolation_rejects_shared_namespace_or_venue():
    with pytest.raises(ProductionGuardError, match="account namespace"):
        validate_account_isolation({
            "testnet_account": "ACCOUNT-A",
            "production_account": "ACCOUNT-A",
            "testnet_credentials": "/etc/trading-prod/ACCOUNT-A/credentials.env",
            "production_credentials": "/etc/trading-prod/ACCOUNT-A/credentials.env",
            "testnet_base_url": "https://testnet.binancefuture.com",
            "production_base_url": "https://testnet.binancefuture.com",
        })


def test_account_isolation_accepts_distinct_explicit_boundaries():
    result = validate_account_isolation({
        "testnet_account": "TESTNET-A",
        "production_account": "PROD-A",
        "testnet_credentials": "/etc/trading-testnet/TESTNET-A/credentials.env",
        "production_credentials": "/etc/trading-prod/PROD-A/credentials.env",
        "testnet_base_url": "https://testnet.binancefuture.com",
        "production_base_url": "https://fapi.binance.com",
    })
    assert result["isolated"] is True


def test_symlinked_kill_switch_is_rejected(tmp_path):
    external = tmp_path.parent / "external-kill-switch-clear"
    external.write_text("CLEAR\n")
    link = tmp_path / "KILL_SWITCH_CLEAR"
    try:
        link.symlink_to(external)
    except OSError:
        return
    with pytest.raises(ProductionGuardError, match="regular"):
        validate_runtime_config(
            {"environment": "PRODUCTION", "production_enabled": True, "canary": True, "api_account": "PROD-A"},
            tmp_path,
        )
