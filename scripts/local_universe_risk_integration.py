"""Local runtime-universe + portfolio gross/net risk receipt (no network)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "target" / "release"))
from lattice_py import projected_portfolio_exposure
from scripts.runtime_universe import RuntimeUniverse, plan_startup_admission


def _row(symbol: str) -> dict[str, object]:
    return {"symbol": symbol, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "pricePrecision": 2, "quantityPrecision": 3, "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01"}, {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001"}, {"filterType": "NOTIONAL", "minNotional": "0.1", "maxNotional": "1000"}]}


def run_receipt() -> dict[str, object]:
    exchange_info = {"symbols": [_row("BTCUSDT"), _row("ETHUSDT")]}
    runtime = RuntimeUniverse.from_metadata(exchange_info, requested=("BTCUSDT", "ETHUSDT"))
    startup_symbols = list(runtime.symbols)
    startup_reload = runtime.refresh_metadata(exchange_info)
    startup_admission = plan_startup_admission(
        metadata={symbol: row for symbol, row in ((row["symbol"], row) for row in exchange_info["symbols"])},
        requested=("BTCUSDT", "ETHUSDT"),
        desired_quantities={"BTCUSDT": "0.0129", "ETHUSDT": "0.001"},
        prices={"BTCUSDT": "100", "ETHUSDT": "100"},
        account={"available_margin": "1000"},
        risk={"gross_budget": "1.5", "net_budget": "1000", "pending_budget": "1000", "volatility_budget": "1000", "concentration_limit": "1", "liquidity_fraction": "1"},
    )

    # Hedged instruments have zero net notional but still consume additive gross budget.
    portfolio_allowed = projected_portfolio_exposure(
        [(0.0, 0.005, 0.0, 0.005, True, 100.0), (0.0, 0.0, 0.005, 0.005, False, 100.0)],
        2.0,
        0.01,
    )
    portfolio_gross_block = projected_portfolio_exposure(
        [(0.0, 0.0, 0.0, 0.02, True, 100.0), (0.0, 0.0, 0.0, 0.02, False, 100.0)],
        3.0,
        0.01,
    )

    runtime.state_for("BTCUSDT").owned_open_orders = 1
    blocked_remove = runtime.apply_hot_changes({"BTCUSDT": "remove"})
    drain = runtime.apply_hot_changes({"BTCUSDT": "drain"})
    blocked_reconcile = runtime.reconcile("BTCUSDT", owned_open_orders=1, nonzero_positions=0)
    clean_reconcile = runtime.reconcile("BTCUSDT", owned_open_orders=0, nonzero_positions=0)
    removed = runtime.apply_hot_changes({"BTCUSDT": "remove"})
    return {
        "status": "PASS_LOCAL_UNIVERSE_RISK_INTEGRATION" if (
            startup_reload == (True, "refreshed")
            and startup_admission["active_symbols"] == ("BTCUSDT", "ETHUSDT")
            and startup_admission["quantities"] == {"BTCUSDT": "0.012", "ETHUSDT": "0.001"}
            and startup_admission["orders_submitted"] == 0
            and portfolio_allowed[0] == "allowed"
            and abs(portfolio_allowed[1] - 2.0) < 1e-12
            and abs(portfolio_allowed[2]) < 1e-12
            and portfolio_gross_block[0] == "grossnotionalexceeded"
            and blocked_remove == (False, "must_drain_before_removal")
            and drain == (True, "applied")
            and blocked_reconcile == (False, "orders_remain")
            and clean_reconcile == (True, "terminal_clean")
            and removed == (True, "applied")
        ) else "BLOCKED",
        "startup_metadata_reload": {"symbols": startup_symbols, "result": startup_reload},
        "startup_admission": startup_admission,
        "runtime_hot_update": {"drain": drain, "remove": removed, "final_symbols": list(runtime.symbols)},
        "venue_drain": {"exercised": False, "status": "NOT_PROVEN", "reason": "no venue or live subscription used"},
        "risk": {"hedged_allowed": portfolio_allowed, "gross_blocked": portfolio_gross_block},
        "reconciliation": {"blocked": blocked_reconcile, "clean": clean_reconcile},
        "venue_connected": False,
        "orders_submitted": 0,
        "production_readiness": "NOT_READY",
        "evidence_boundary": "local RuntimeUniverse plus native Rust/PyO3 portfolio risk only; no NT LiveNode reconfiguration, venue drain, orders, Testnet, or production evidence",
    }


if __name__ == "__main__":
    output = run_receipt()
    (ROOT / "evidence" / "LOCAL-UNIVERSE-RISK-INTEGRATION-latest.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, sort_keys=True))
