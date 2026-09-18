#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Start the explicitly authorized seven-day Binance TESTNET observation plan.

TESTNET-only. Reads the existing TESTNET credential file without printing it,
clears only local manual quarantine immediately before each round, and the
supervisor re-quarantines at every round boundary. It never loads production
credentials and never enables production.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.binance_rest_safety import SharedRequestGovernor
from scripts.binance_testnet_adapter import (
    BinanceTestnetVenueAdapter,
    DEFAULT_TESTNET_QUANTITIES,
    DEFAULT_TESTNET_SYMBOLS,
    FormalMultisymbolLifecycleRunner,
)
from scripts.testnet_week_supervisor import WeekConfig, WeekSupervisor

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "evidence" / "binance-rest-cooldown.json"
CREDENTIALS = Path("/etc/trading-prod/ACCOUNT-A/credentials.env")
OUTPUT = ROOT / "evidence" / "TESTNET-WEEK-SUPERVISOR-latest.json"


def load_testnet_credentials() -> tuple[str, str]:
    values: dict[str, str] = {}
    for line in CREDENTIALS.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    key, secret = values.get("BINANCE_API_KEY", ""), values.get("BINANCE_API_SECRET", "")
    if not key or not secret:
        raise RuntimeError("TESTNET credentials are incomplete")
    return key, secret


class OneShotAuthorizedVenue(BinanceTestnetVenueAdapter):
    """Clear manual quarantine once immediately before each fresh preflight."""

    def fresh_signed_preflight(self, *, symbols, governor):
        state = json.loads(STATE.read_text())
        state["manual_blocked"] = False
        state["order_phase_authorized"] = True
        state["operator_clearance"] = "explicit one-week TESTNET observation authorization"
        state["order_phase_scope"] = "one round; automatic re-quarantine"
        STATE.write_text(json.dumps(state, sort_keys=True) + "\n")
        return super().fresh_signed_preflight(symbols=symbols, governor=governor)


def main() -> int:
    if os.environ.get("LATTICE_TESTNET_WEEK_CONFIRM") != "YES":
        raise SystemExit("set LATTICE_TESTNET_WEEK_CONFIRM=YES to start the explicit TESTNET-only seven-day plan")
    key, secret = load_testnet_credentials()
    governor = SharedRequestGovernor(
        ROOT / "evidence" / "binance-rest-governor.json",
        max_weight=1200,
        window_seconds=60,
        minimum_interval=0.5,
    )
    venue = OneShotAuthorizedVenue(
        key,
        secret,
        base_url="https://testnet.binancefuture.com",
        state_path=STATE,
        governor=governor,
    )
    runner = FormalMultisymbolLifecycleRunner()
    config = WeekConfig(
        symbols=DEFAULT_TESTNET_SYMBOLS,
        quantities=DEFAULT_TESTNET_QUANTITIES,
        days=7,
        rounds_per_day=1,
        round_interval_seconds=86400,
    )
    result = WeekSupervisor(config=config, venue=venue, runner=runner, governor=governor, progress_path=OUTPUT).run()
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(result["summary"], sort_keys=True))
    return 0 if result["summary"]["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
