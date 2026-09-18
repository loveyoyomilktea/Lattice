"""Offline-friendly Hyperliquid public address structure analyzer.

The client only calls Hyperliquid's public ``info`` POST endpoint and never
submits orders or signs requests.  Analysis is deliberately separate from
transport so fixtures can exercise the complete report without network access.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

DEFAULT_INFO_URL = "https://api.hyperliquid.xyz/info"
INFO_TYPES = (
    "userFills",
    "historicalOrders",
    "clearinghouseState",
    "portfolio",
    "userFees",
    "userFunding",
)


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _items(value: Any) -> list[Mapping[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, Mapping)]
    return []


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _is_alo(order: Mapping[str, Any]) -> bool:
    nested = order.get("order", order)
    if not isinstance(nested, Mapping):
        return False
    order_type = nested.get("t", nested.get("type"))
    if isinstance(order_type, Mapping):
        limit = order_type.get("limit", order_type)
        if isinstance(limit, Mapping) and "tif" in limit:
            return str(limit.get("tif", "")).lower() == "alo"
    return str(nested.get("tif", "")).lower() == "alo"


def _position_value(position: Mapping[str, Any]) -> tuple[float, float]:
    value = _number(position.get("positionValue"))
    size = _number(position.get("szi"))
    if value == 0.0 and size:
        value = abs(size * _number(position.get("entryPx")))
    signed = (1.0 if size >= 0 else -1.0) * abs(value)
    return abs(value), signed


def analyze_address(
    address: str,
    payload: Mapping[str, Any],
    *,
    requested_limit: int | None = None,
) -> dict[str, Any]:
    """Build a deterministic, explicitly caveated report from info responses."""
    if not address or not isinstance(address, str):
        raise ValueError("address must be a non-empty string")
    warnings: list[str] = [
        "Endpoint responses do not share an enforced time window; ratios and PnL are all-time/as-returned snapshots",
        "userFills and historicalOrders completeness depends on endpoint pagination/limits",
    ]
    fills = _items(payload.get("userFills"))
    orders = _items(payload.get("historicalOrders"))

    maker = [fill for fill in fills if fill.get("crossed") is False]
    taker = [fill for fill in fills if fill.get("crossed") is True]
    maker_notional = sum(abs(_number(x.get("px")) * _number(x.get("sz"))) for x in maker)
    taker_notional = sum(abs(_number(x.get("px")) * _number(x.get("sz"))) for x in taker)
    if any("crossed" not in fill for fill in fills):
        warnings.append("userFills entries missing crossed; maker/taker totals exclude them")

    fill_coins = sorted({str(x["coin"]) for x in fills if x.get("coin") is not None})
    order_coins = sorted({str(x["coin"]) for x in orders if x.get("coin") is not None})
    positions = []
    state = payload.get("clearinghouseState")
    if isinstance(state, Mapping):
        positions = [x.get("position", x) for x in _items(state.get("assetPositions"))]
    gross = net = 0.0
    for position in positions:
        if isinstance(position, Mapping):
            gross_part, net_part = _position_value(position)
            gross += gross_part
            net += net_part

    fees_source = payload.get("userFees")
    if isinstance(fees_source, Mapping) and fees_source.get("dailyUserFees") is not None:
        fees = _number(fees_source.get("dailyUserFees"))
    else:
        fees = sum(_number(x.get("fee")) for x in fills)
        if fees_source is not None:
            warnings.append("userFees has no dailyUserFees scalar; fees use returned fill-level fee sum")
    funding = sum(_number((x.get("delta") or {}).get("usdc")) for x in _items(payload.get("userFunding")))
    closed_pnl = sum(_number(x.get("closedPnl")) for x in fills)
    missing = [name for name in INFO_TYPES if name not in payload]
    for name in missing:
        warnings.append(f"{name} response missing; related metrics may be incomplete")
    if requested_limit is not None:
        for name, values in (("userFills", fills), ("historicalOrders", orders)):
            if len(values) >= requested_limit:
                warnings.append(f"{name} reached requested limit and may be truncated")
        if len(fills) >= requested_limit:
            warnings.append("closedPnl may be incomplete because userFills is truncated")
    if "closedPnl" not in fills[0] if fills else False:
        warnings.append("userFills lacks closedPnl; closed PnL is incomplete")

    return {
        "address": address,
        "execution": {
            "maker_count": len(maker),
            "taker_count": len(taker),
            "maker_notional": maker_notional,
            "taker_notional": taker_notional,
            "maker_taker_ratio": _ratio(maker_notional, taker_notional),
            "maker_taker_count_ratio": _ratio(len(maker), len(taker)),
        },
        "orders": {
            "order_count": len(orders),
            "alo_count": sum(_is_alo(order) for order in orders),
            "alo_ratio": _ratio(sum(_is_alo(order) for order in orders), len(orders)),
        },
        "breadth": {"fill_coins": fill_coins, "order_coins": order_coins, "position_count": len(positions)},
        "snapshot": {"gross_position_value": gross, "net_position_value": net},
        "pnl": {"fees": fees, "funding": funding, "closed_pnl": closed_pnl},
        "warnings": warnings,
    }


class HyperliquidAddressAnalyzer:
    """Read-only official info API client with injectable transport."""

    def __init__(self, transport: Callable[[dict[str, Any]], Any] | None = None, *, url: str = DEFAULT_INFO_URL):
        self.url = url
        self._transport = transport or self._post

    def _post(self, payload: dict[str, Any]) -> Any:
        request = Request(self.url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=30) as response:  # noqa: S310 - fixed public info endpoint, read-only
            return json.load(response)

    def fetch(self, address: str) -> dict[str, Any]:
        return {kind: self._transport({"type": kind, "user": address}) for kind in INFO_TYPES}

    def analyze(self, address: str, *, requested_limit: int | None = None) -> dict[str, Any]:
        return analyze_address(address, self.fetch(address), requested_limit=requested_limit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("--url", default=DEFAULT_INFO_URL)
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args(argv)
    print(json.dumps(HyperliquidAddressAnalyzer(url=args.url).analyze(args.address), indent=args.indent, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
