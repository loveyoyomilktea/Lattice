from __future__ import annotations

import json

import pytest

from scripts.binance_rest_safety import SharedRequestGovernor
from scripts.testnet_week_supervisor import (
    SupervisorError,
    WeekConfig,
    WeekSupervisor,
    classify_runner_output,
    plan_receipt,
)


class FakeVenue:
    def __init__(self, preflight_status="PASS", readback=None):
        self.preflight_calls = 0
        self.cleanup_calls = []
        self.readback_calls = 0
        self.quarantine_calls = []
        self.preflight_status = preflight_status
        self.readback_value = readback or {"open_orders": [], "nonzero_positions": []}

    def fresh_signed_preflight(self, *, symbols, governor):
        self.preflight_calls += 1
        return {"status": self.preflight_status, "open_orders": [], "nonzero_positions": [], "symbols": list(symbols)}

    def cleanup(self, *, owner_token, symbols, governor):
        self.cleanup_calls.append((owner_token, tuple(symbols)))
        return {"status": "PASS", "owner_token": owner_token}

    def readback(self, *, symbols, governor):
        self.readback_calls += 1
        return self.readback_value

    def quarantine(self, *, reason):
        self.quarantine_calls.append(reason)


class FakeRunner:
    def __init__(self, status="PASS"):
        self.calls = []
        self.status = status

    def run_round(self, *, owner_token, symbols, quantities):
        self.calls.append((owner_token, tuple(symbols), dict(quantities)))
        return {"status": self.status, "orders_submitted": len(symbols)}


def supervisor(tmp_path, venue=None, runner=None, **kwargs):
    config = WeekConfig(symbols=("BTCUSDT", "ETHUSDT"), quantities={"BTCUSDT": "0.001", "ETHUSDT": "0.01"}, round_interval_seconds=0, **kwargs)
    governor = SharedRequestGovernor(tmp_path / "governor.json", max_weight=100, minimum_interval=0)
    return WeekSupervisor(config, venue or FakeVenue(), runner or FakeRunner(), governor)


def test_lifecycle_owner_token_is_broker_safe():
    from scripts.testnet_week_supervisor import LifecycleOwner
    token = LifecycleOwner().acquire("2026-09-18-d01-r01")
    assert len(token) <= 9
    assert all(ch.isalnum() or ch in "-_" for ch in token)


def test_config_requires_explicit_symbol_quantity_mapping():
    with pytest.raises(ValueError, match="exactly every symbol"):
        WeekConfig(("BTCUSDT",), {"ETHUSDT": "0.001"})


def test_three_day_plan_is_allowed():
    config = WeekConfig(("BTCUSDT",), {"BTCUSDT": "0.001"}, days=3)
    assert config.days == 3


def test_plan_is_explicit_and_network_free():
    receipt = plan_receipt(WeekConfig(("BTCUSDT",), {"BTCUSDT": "0.001"}))
    assert receipt["mode"] == "PLAN_ONLY"
    assert receipt["network_calls"] == 0
    assert receipt["orders_submitted"] == 0
    assert "fresh_signed_preflight_each_round" in receipt["required_gates"]


def test_success_runs_seven_fresh_preflights_and_requarantines(tmp_path):
    venue, runner = FakeVenue(), FakeRunner()
    result = supervisor(tmp_path, venue, runner).run(start_day=__import__("datetime").date(2026, 9, 18))
    assert result["summary"] == {
        "status": "PASS",
        "planned_rounds": 7,
        "completed_rounds": 7,
        "successful_rounds": 7,
        "stopped_reason": None,
        "automatic_re_quarantine": True,
    }
    assert venue.preflight_calls == 7
    assert len(venue.cleanup_calls) == 7
    assert venue.readback_calls == 7
    assert len(venue.quarantine_calls) == 7
    assert len(runner.calls) == 7
    assert all(r["request_governor"] == {} for r in result["daily_receipts"])


def test_preflight_failure_stops_without_retry_but_requarantines(tmp_path):
    venue, runner = FakeVenue(preflight_status="BLOCKED"), FakeRunner()
    result = supervisor(tmp_path, venue, runner).run()
    assert result["summary"]["status"] == "FAIL_CLOSED_INCIDENT"
    assert result["summary"]["completed_rounds"] == 1
    assert venue.preflight_calls == 1
    assert runner.calls == []
    assert venue.cleanup_calls == []
    assert len(venue.quarantine_calls) == 1
    assert result["daily_receipts"][0]["status"] == "FAIL_CLOSED_INCIDENT"


@pytest.mark.parametrize("marker", ["OrderRejected", "OrderDenied", "PendingExceedsExposure", "-2027", "client ID budget", "NOTIONAL_BELOW_MINIMUM", "segfault"])
def test_runner_output_markers_are_fail_closed_even_with_zero_exit(marker):
    assert marker in classify_runner_output("runner output: " + marker, "")


def test_nonempty_stderr_is_fail_closed_even_with_zero_exit():
    assert "RUNNER_STDERR_NONEMPTY" in classify_runner_output("normal stdout", "warning from runner")


def test_notional_family_is_fail_closed():
    assert "NOTIONAL" in classify_runner_output("exchange rejected: NOTIONAL", "")


def test_twenty_five_symbol_preflight_requires_explicit_active_admission(tmp_path):
    symbols = tuple(f"S{i:02d}" for i in range(25))
    quantities = {symbol: "1" for symbol in symbols}
    config = WeekConfig(symbols, quantities, round_interval_seconds=0)
    governor = SharedRequestGovernor(tmp_path / "governor.json", max_weight=100, minimum_interval=0)
    result = WeekSupervisor(config, FakeVenue(), FakeRunner(), governor).run()
    assert result["summary"]["status"] == "FAIL_CLOSED_INCIDENT"
    assert "active admission" in result["daily_receipts"][0]["errors"][0]


def test_nonclean_readback_downgrades_lifecycle_and_stops(tmp_path):
    venue, runner = FakeVenue(readback={"open_orders": 1, "nonzero_positions": []}), FakeRunner()
    result = supervisor(tmp_path, venue, runner).run()
    assert result["summary"]["status"] == "FAIL_CLOSED_INCIDENT"
    assert result["daily_receipts"][0]["status"] == "FAIL_CLOSED_INCIDENT"
    assert any("terminal-clean" in error for error in result["daily_receipts"][0]["errors"])
    assert len(runner.calls) == 1


def test_lifecycle_runner_failure_does_not_retry(tmp_path):
    venue, runner = FakeVenue(), FakeRunner(status="FAIL")
    result = supervisor(tmp_path, venue, runner).run()
    assert result["summary"]["completed_rounds"] == 1
    assert venue.preflight_calls == 1
    assert len(venue.cleanup_calls) == 1
    assert len(venue.quarantine_calls) == 1
    assert result["daily_receipts"][0]["status"] == "FAIL_CLOSED_INCIDENT"
