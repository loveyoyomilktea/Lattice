#!/root/nt-v2-market-maker/.venv-nt-rc4/bin/python
"""Credential-free Binance Futures TESTNET public L2/metadata preflight.

This performs only public REST GET requests. It never loads credentials,
creates an NT node, registers execution, or submits orders.
"""
from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from pathlib import Path
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.binance_rest_safety import safe_urlopen

BASE_URL = "https://testnet.binancefuture.com"
SYMBOLS = tuple(
    symbol.strip().upper()
    for symbol in os.environ.get("LATTICE_TESTNET_SYMBOLS", "BTCUSDT,ETHUSDT").split(",")
    if symbol.strip()
)


def get(path: str):
    request = Request(
        BASE_URL + path,
        headers={"User-Agent": "Project-Lattice-readonly-probe/1.0"},
    )
    with safe_urlopen(request, timeout=15, category=f"public:GET:{path.split('?')[0]}") as response:
        return json.load(response)


def main() -> int:
    exchange_info = get("/fapi/v1/exchangeInfo")
    results = {}
    for symbol in SYMBOLS:
        depth = get(f"/fapi/v1/depth?symbol={symbol}&limit=20")
        rows = [item for item in exchange_info.get("symbols", []) if item.get("symbol") == symbol]
        metadata = rows[0] if len(rows) == 1 else None
        bids, asks = depth.get("bids", []), depth.get("asks", [])
        best_bid = Decimal(bids[0][0]) if bids else None
        best_ask = Decimal(asks[0][0]) if asks else None
        results[symbol] = {
            "metadata_matches": len(rows),
            "status": metadata.get("status") if metadata else None,
            "contract_type": metadata.get("contractType") if metadata else None,
            "quote_asset": metadata.get("quoteAsset") if metadata else None,
            "price_precision": metadata.get("pricePrecision") if metadata else None,
            "quantity_precision": metadata.get("quantityPrecision") if metadata else None,
            "depth_bids": len(bids),
            "depth_asks": len(asks),
            "last_update_id": depth.get("lastUpdateId"),
            "best_bid": str(best_bid) if best_bid is not None else None,
            "best_ask": str(best_ask) if best_ask is not None else None,
            "crossed": best_bid is not None and best_ask is not None and best_bid >= best_ask,
            "status_ok": metadata is not None and metadata.get("status") == "TRADING",
        }
    passed = all(
        value["metadata_matches"] == 1
        and value["status_ok"]
        and value["depth_bids"] > 0
        and value["depth_asks"] > 0
        and not value["crossed"]
        for value in results.values()
    )
    print(json.dumps({
        "phase": "L18 Binance Futures TESTNET public REST L2 metadata preflight",
        "symbols": list(SYMBOLS),
        "results": results,
        "credentials_used": False,
        "execution_client": False,
        "orders_submitted": 0,
        "status": "PASS_PUBLIC_REST_ONLY" if passed else "BLOCKED",
        "evidence_boundary": "Public REST depth snapshots and exchangeInfo only; not NT native DataEngine receipt, WebSocket sequence/recovery, execution, fill, or production evidence.",
    }, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
