"""Fail-closed, one-week TESTNET supervisor orchestration.

This module contains no venue client and never contacts the network by itself.
A caller must inject a signed venue adapter and a lifecycle runner.  The CLI is
plan-only; an order-enabled run is deliberately not exposed here.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.binance_rest_safety import SharedRequestGovernor


FAIL_CLOSED_RUNNER_MARKERS = (
    "OrderRejected", "OrderDenied", "PendingExceedsExposure", "-2027",
    "client ID budget", "clientOrderId", "NOTIONAL", "NOTIONAL_BELOW_MINIMUM", "segfault",
    "segmentation fault", "panic", "channel closed", "residual",
)


def classify_runner_output(stdout: str, stderr: str) -> list[str]:
    """Classify unsafe runner evidence; exit code zero never overrides it."""
    stdout = str(stdout or "")
    stderr = str(stderr or "")
    combined = f"{stdout}\n{stderr}"
    markers = [marker for marker in FAIL_CLOSED_RUNNER_MARKERS if marker.lower() in combined.lower()]
    if stderr.strip():
        markers.append("RUNNER_STDERR_NONEMPTY")
    return list(dict.fromkeys(markers))


class SupervisorError(RuntimeError):
    """A safety gate failed; the supervisor must stop without retrying."""


@dataclass(frozen=True)
class WeekConfig:
    symbols: tuple[str, ...]
    quantities: Mapping[str, str]
    days: int = 7
    rounds_per_day: int = 1
    max_request_weight: int = 1200
    min_request_interval: float = 0.5
    round_interval_seconds: float = 86_400.0
    evidence_classification: str = "OBSERVATION_ONLY"

    def __post_init__(self) -> None:
        symbols = tuple(s.strip().upper() for s in self.symbols)
        if not symbols or any(not s for s in symbols) or len(set(symbols)) != len(symbols):
            raise ValueError("symbols must be a non-empty unique explicit list")
        if set(self.quantities) != set(symbols):
            raise ValueError("quantities must explicitly cover exactly every symbol")
        for symbol, quantity in self.quantities.items():
            if not isinstance(quantity, str) or not quantity.strip() or quantity.strip().startswith("-"):
                raise ValueError(f"invalid explicit quantity for {symbol}")
        if self.days not in (3, 7) or self.rounds_per_day < 1:
            raise ValueError("supervisor days must be exactly 3 or 7")
        if self.max_request_weight < 1 or self.min_request_interval < 0 or self.round_interval_seconds < 0:
            raise ValueError("invalid request governor or round interval limits")
        object.__setattr__(self, "symbols", symbols)
        object.__setattr__(self, "quantities", {s: self.quantities[s] for s in symbols})

    def as_receipt(self) -> dict[str, Any]:
        return {
            "days": self.days,
            "rounds_per_day": self.rounds_per_day,
            "symbols": list(self.symbols),
            "quantities": dict(self.quantities),
            "max_request_weight": self.max_request_weight,
            "min_request_interval": self.min_request_interval,
            "round_interval_seconds": self.round_interval_seconds,
            "evidence_classification": self.evidence_classification,
        }


class SignedVenue(Protocol):
    def fresh_signed_preflight(self, *, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]: ...
    def cleanup(self, *, owner_token: str, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]: ...
    def readback(self, *, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]: ...
    def quarantine(self, *, reason: str) -> None: ...


class LifecycleRunner(Protocol):
    def run_round(self, *, owner_token: str, symbols: Sequence[str], quantities: Mapping[str, str]) -> Mapping[str, Any]: ...


@dataclass
class LifecycleOwner:
    """Single owner token for one round; no global cancel-all fallback."""

    owner_token: str | None = None

    def acquire(self, round_id: str) -> str:
        if self.owner_token is not None:
            raise SupervisorError("lifecycle owner already active")
        self.owner_token = f"w{uuid.uuid4().hex[:8]}"
        return self.owner_token

    def release(self) -> None:
        self.owner_token = None


@dataclass
class WeekSupervisor:
    config: WeekConfig
    venue: SignedVenue
    runner: LifecycleRunner
    governor: SharedRequestGovernor
    clock: Callable[[], float] = time.time
    owner: LifecycleOwner = field(default_factory=LifecycleOwner)
    progress_path: Path | None = None

    def _round_receipt(self, round_id: str, day_index: int, started_at: str) -> dict[str, Any]:
        return {
            "round_id": round_id,
            "day_index": day_index,
            "started_at": started_at,
            "status": "NOT_STARTED",
            "preflight": None,
            "lifecycle": None,
            "cleanup": None,
            "readback": None,
            "re_quarantine": None,
            "errors": [],
            "request_governor": None,
        }

    @staticmethod
    def _remote_clean(readback: Mapping[str, Any]) -> bool:
        return readback.get("open_orders") in ([], 0) and readback.get("nonzero_positions") in ([], 0)

    def _write_progress(self, rounds: list[dict[str, Any]], stopped_reason: str | None) -> None:
        if self.progress_path is None:
            return
        successful = sum(r["status"] == "PASS" for r in rounds)
        payload = {
            "schema": "lattice.testnet_week_supervisor.v1",
            "evidence_boundary": "TESTNET observation only; production forbidden",
            "config": self.config.as_receipt(),
            "summary": {
                "status": "PASS" if len(rounds) == self.config.days * self.config.rounds_per_day and successful == len(rounds) else ("FAIL_CLOSED_INCIDENT" if stopped_reason else "IN_PROGRESS"),
                "planned_rounds": self.config.days * self.config.rounds_per_day,
                "completed_rounds": len(rounds),
                "successful_rounds": successful,
                "stopped_reason": stopped_reason,
                "automatic_re_quarantine": all(r["re_quarantine"] is True for r in rounds),
            },
            "daily_receipts": rounds,
        }
        self.progress_path.parent.mkdir(parents=True, exist_ok=True)
        self.progress_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")

    def run(self, *, start_day: date | None = None) -> dict[str, Any]:
        """Run only through injected adapters; every failed gate stops immediately."""
        start_day = start_day or datetime.now(timezone.utc).date()
        rounds: list[dict[str, Any]] = []
        stopped_reason: str | None = None
        for day_index in range(self.config.days):
            for round_index in range(self.config.rounds_per_day):
                round_id = f"{start_day.isoformat()}-d{day_index + 1:02d}-r{round_index + 1:02d}"
                receipt = self._round_receipt(round_id, day_index + 1, datetime.now(timezone.utc).isoformat())
                rounds.append(receipt)
                owner_token: str | None = None
                try:
                    # Fresh signed preflight is intentionally called once per round.
                    preflight = self.venue.fresh_signed_preflight(symbols=self.config.symbols, governor=self.governor)
                    receipt["preflight"] = dict(preflight)
                    if preflight.get("status") != "PASS" or preflight.get("open_orders") not in ([], 0) or preflight.get("nonzero_positions") not in ([], 0):
                        raise SupervisorError("fresh signed preflight did not prove a clean account")
                    if len(self.config.symbols) == 25 and preflight.get("active_admission", {}).get("status") != "PASS":
                        raise SupervisorError("25-symbol active admission was not explicitly PASS")
                    owner_token = self.owner.acquire(round_id)
                    lifecycle = self.runner.run_round(owner_token=owner_token, symbols=self.config.symbols, quantities=self.config.quantities)
                    receipt["lifecycle"] = dict(lifecycle)
                    markers = classify_runner_output(str(lifecycle.get("stdout", "")), str(lifecycle.get("stderr", "")))
                    if markers:
                        raise SupervisorError("FAIL_CLOSED_RUNNER_OUTPUT: " + ", ".join(markers))
                    if lifecycle.get("status") not in ("PASS", "PARTIAL"):
                        raise SupervisorError("lifecycle runner failed")
                    receipt["status"] = "PASS" if lifecycle.get("status") == "PASS" else "PARTIAL"
                except Exception as error:  # fail closed; deliberately no retry
                    receipt["status"] = "FAIL_CLOSED_INCIDENT"
                    receipt["errors"].append(f"{type(error).__name__}: {error}")
                    stopped_reason = str(error)
                finally:
                    if owner_token is not None:
                        try:
                            receipt["cleanup"] = dict(self.venue.cleanup(owner_token=owner_token, symbols=self.config.symbols, governor=self.governor))
                            if receipt["cleanup"].get("status") != "PASS":
                                receipt["status"] = "FAIL_CLOSED_INCIDENT"
                                receipt["errors"].append("cleanup did not prove clean")
                                stopped_reason = "cleanup did not prove clean"
                            receipt["readback"] = dict(self.venue.readback(symbols=self.config.symbols, governor=self.governor))
                            if not self._remote_clean(receipt["readback"]):
                                receipt["status"] = "FAIL_CLOSED_INCIDENT"
                                receipt["errors"].append("independent readback is not terminal-clean")
                                stopped_reason = "independent readback is not terminal-clean"
                        except Exception as error:
                            receipt["status"] = "FAIL_CLOSED_INCIDENT"
                            receipt["errors"].append(f"cleanup/readback {type(error).__name__}: {error}")
                        finally:
                            self.owner.release()
                    try:
                        # Re-quarantine is unconditional, including failed rounds.
                        self.venue.quarantine(reason=f"automatic end-of-round quarantine:{round_id}")
                        receipt["re_quarantine"] = True
                    except Exception as error:
                        receipt["status"] = "FAIL_CLOSED_INCIDENT"
                        receipt["re_quarantine"] = False
                        receipt["errors"].append(f"re-quarantine {type(error).__name__}: {error}")
                    receipt["request_governor"] = self.governor_snapshot()
                    self._write_progress(rounds, stopped_reason)
                if stopped_reason is not None:
                    break
                if day_index < self.config.days - 1 and self.config.round_interval_seconds > 0:
                    time.sleep(self.config.round_interval_seconds)
            if stopped_reason is not None:
                break
        successful = sum(r["status"] == "PASS" for r in rounds)
        summary_status = "PASS" if len(rounds) == self.config.days * self.config.rounds_per_day and successful == len(rounds) else "FAIL_CLOSED_INCIDENT"
        return {
            "schema": "lattice.testnet_week_supervisor.v1",
            "evidence_boundary": "TESTNET design/orchestration only; production forbidden",
            "config": self.config.as_receipt(),
            "summary": {
                "status": summary_status,
                "planned_rounds": self.config.days * self.config.rounds_per_day,
                "completed_rounds": len(rounds),
                "successful_rounds": successful,
                "stopped_reason": stopped_reason,
                "automatic_re_quarantine": all(r["re_quarantine"] is True for r in rounds),
            },
            "daily_receipts": rounds,
        }

    def governor_snapshot(self) -> Mapping[str, Any]:
        # Keep this local and side-effect-free; the shared governor owns the file.
        try:
            return json.loads(self.governor.path.read_text()) if self.governor.path.exists() else {}
        except (OSError, json.JSONDecodeError):
            return {"status": "UNREADABLE"}


def plan_receipt(config: WeekConfig) -> dict[str, Any]:
    return {
        "schema": "lattice.testnet_week_supervisor.v1",
        "mode": "PLAN_ONLY",
        "network_calls": 0,
        "orders_submitted": 0,
        "config": config.as_receipt(),
        "required_gates": [
            "fresh_signed_preflight_each_round",
            "single_lifecycle_owner_token",
            "shared_global_request_governor",
            "cleanup_then_independent_readback",
            "automatic_re_quarantine_each_round",
            "fail_closed_without_retry",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan-only seven-day TESTNET supervisor")
    parser.add_argument("--symbol", action="append", required=True, help="explicit symbol; repeatable")
    parser.add_argument("--quantity", action="append", required=True, help="SYMBOL=DECIMAL; repeatable")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    quantities: dict[str, str] = {}
    for item in args.quantity:
        if "=" not in item:
            parser.error("--quantity must be SYMBOL=DECIMAL")
        symbol, quantity = item.split("=", 1)
        if symbol.upper() in quantities:
            parser.error("duplicate --quantity symbol")
        quantities[symbol.upper()] = quantity
    try:
        receipt = plan_receipt(WeekConfig(tuple(args.symbol), quantities))
    except ValueError as error:
        parser.error(str(error))
    rendered = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
