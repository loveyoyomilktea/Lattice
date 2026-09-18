"""Fail-closed Binance Futures TESTNET adapters.

This module is intentionally limited to the Binance Futures TESTNET host.  It
contains no credential loading and has no retry loop.  Network access occurs
only when an injected caller explicitly invokes the venue adapter; importing
this module is offline-safe.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.binance_rest_safety import (
    SharedRequestGovernor,
    safe_urlopen,
)

DEFAULT_TESTNET_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TESTNET_SYMBOLS = (
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "SOLUSDT",
    "DOGEUSDT", "ADAUSDT", "TRXUSDT", "LINKUSDT", "AVAXUSDT",
    "AMZNUSDT", "METAUSDT", "NVDAUSDT", "GOOGLUSDT", "TSLAUSDT",
    "COINUSDT", "MSTRUSDT", "PLTRUSDT", "HOODUSDT", "INTCUSDT",
    "SPYUSDT", "QQQUSDT", "EWJUSDT", "SAMSUNGUSDT", "SKHYNIXUSDT",
)
DEFAULT_TESTNET_QUANTITIES = {
    "BTCUSDT": "0.001", "ETHUSDT": "0.01", "BNBUSDT": "0.01", "XRPUSDT": "10", "SOLUSDT": "0.1",
    "DOGEUSDT": "100", "ADAUSDT": "100", "TRXUSDT": "100", "LINKUSDT": "1", "AVAXUSDT": "1",
    "AMZNUSDT": "0.1", "METAUSDT": "0.1", "NVDAUSDT": "0.1", "GOOGLUSDT": "0.1", "TSLAUSDT": "0.1",
    "COINUSDT": "0.1", "MSTRUSDT": "0.1", "PLTRUSDT": "0.1", "HOODUSDT": "0.1", "INTCUSDT": "0.1",
    "SPYUSDT": "0.1", "QQQUSDT": "0.1", "EWJUSDT": "0.1", "SAMSUNGUSDT": "0.1", "SKHYNIXUSDT": "0.1",
}


class BinanceTestnetVenueAdapter:
    """Signed REST adapter implementing :mod:`testnet_week_supervisor`'s protocol.

    ``transport`` is injectable for offline fixtures.  The adapter never
    broadens cleanup to foreign orders and never retries a failed request.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        *,
        base_url: str = DEFAULT_TESTNET_BASE_URL,
        state_path: str | Path | None = None,
        governor: SharedRequestGovernor | None = None,
        transport: Callable[..., Any] | None = None,
    ) -> None:
        if not base_url.rstrip("/").lower().startswith(DEFAULT_TESTNET_BASE_URL):
            raise ValueError("BinanceTestnetVenueAdapter requires the Binance Futures TESTNET base URL")
        if not api_key or not api_secret:
            raise ValueError("TESTNET adapter requires non-empty credentials")
        self.api_key, self.api_secret = api_key, api_secret
        self.base_url = base_url.rstrip("/")
        self.state_path = Path(state_path) if state_path else None
        self.governor = governor
        self.transport = transport

    def _request(self, method: str, path: str, *, params: Mapping[str, Any] | None = None) -> Any:
        query_params = dict(params or {})
        query_params.update({"timestamp": int(time.time() * 1000), "recvWindow": 5000})
        unsigned = urllib.parse.urlencode(query_params)
        query_params["signature"] = hmac.new(
            self.api_secret.encode(), unsigned.encode(), hashlib.sha256
        ).hexdigest()
        request = urllib.request.Request(
            self.base_url + path + "?" + urllib.parse.urlencode(query_params),
            headers={"X-MBX-APIKEY": self.api_key}, method=method,
        )
        with safe_urlopen(
            request, timeout=20, state_path=self.state_path,
            category=("public:GET:/fapi/v1/exchangeInfo" if path == "/fapi/v1/exchangeInfo" else f"signed:{method}:{path}"), governor=self.governor,
            transport=self.transport,
        ) as response:
            return json.loads(response.read().decode())

    @staticmethod
    def _nonzero_positions(positions: Any) -> list[dict[str, Any]]:
        if not isinstance(positions, list):
            raise RuntimeError("position readback is malformed")
        result = []
        for row in positions:
            if not isinstance(row, dict):
                raise RuntimeError("position readback row is malformed")
            try:
                nonzero = float(str(row.get("positionAmt", "0"))) != 0
            except (TypeError, ValueError) as error:
                raise RuntimeError("position amount is malformed") from error
            if nonzero:
                result.append(row)
        return result

    def _open_orders(self) -> list[dict[str, Any]]:
        orders = self._request("GET", "/fapi/v1/openOrders")
        if not isinstance(orders, list) or any(not isinstance(o, dict) for o in orders):
            raise RuntimeError("open-order readback is malformed")
        return orders

    def fresh_signed_preflight(self, *, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]:
        # Deliberately perform fresh uncached signed reads on every invocation.
        account = self._request("GET", "/fapi/v2/account")
        orders = self._open_orders()
        positions = self._request("GET", "/fapi/v2/positionRisk")
        mode = self._request("GET", "/fapi/v1/positionSide/dual")
        metadata = self._request("GET", "/fapi/v1/exchangeInfo")
        if not isinstance(account, dict) or not isinstance(mode, dict) or not isinstance(mode.get("dualSidePosition"), bool):
            raise RuntimeError("signed preflight response is malformed")
        if not isinstance(metadata, dict) or not isinstance(metadata.get("symbols"), list):
            raise RuntimeError("exchange metadata response is malformed")
        by_symbol = {row.get("symbol"): row for row in metadata["symbols"] if isinstance(row, dict)}
        metadata_valid = all(
            isinstance(by_symbol.get(symbol), dict)
            and by_symbol[symbol].get("status") == "TRADING"
            and by_symbol[symbol].get("contractType") in ("PERPETUAL", "TRADIFI_PERPETUAL")
            and by_symbol[symbol].get("quoteAsset") == "USDT"
            for symbol in symbols
        )
        metadata_invalid_symbols = [
            symbol for symbol in symbols
            if not (
                isinstance(by_symbol.get(symbol), dict)
                and by_symbol[symbol].get("status") == "TRADING"
                and by_symbol[symbol].get("contractType") in ("PERPETUAL", "TRADIFI_PERPETUAL")
                and by_symbol[symbol].get("quoteAsset") == "USDT"
            )
        ]
        active_admission = {
            "status": "PASS" if metadata_valid else "BLOCKED",
            "requested_count": len(symbols),
            "admitted_count": len(symbols) - len(metadata_invalid_symbols),
            "admitted_symbols": [symbol for symbol in symbols if symbol not in metadata_invalid_symbols],
            "rejected_symbols": metadata_invalid_symbols,
        }
        nonzero = self._nonzero_positions(positions)
        hedge = mode["dualSidePosition"]
        clean = not orders and not nonzero
        return {
            "status": "PASS" if account.get("canTrade") is True and hedge and metadata_valid and clean else "BLOCKED",
            "symbols": list(symbols),
            "open_orders": len(orders),
            "nonzero_positions": len(nonzero),
            "position_mode": "HEDGE" if hedge else "NETTING",
            "can_trade": account.get("canTrade"),
            "metadata_valid": metadata_valid,
            "metadata_invalid_symbols": metadata_invalid_symbols,
            "active_admission": active_admission,
        }

    @staticmethod
    def _owned(order: Mapping[str, Any], owner_token: str) -> bool:
        client_id = order.get("clientOrderId", order.get("client_order_id"))
        if not isinstance(client_id, str) or len(client_id) > 36:
            return False
        return client_id.startswith("lc-") and f"-{owner_token}-" in client_id[3:]

    def cleanup(self, *, owner_token: str, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]:
        if not owner_token or any(not isinstance(s, str) or not s for s in symbols):
            raise ValueError("cleanup requires owner token and explicit symbols")
        orders = self._open_orders()
        owned = [o for o in orders if o.get("symbol") in symbols and self._owned(o, owner_token)]
        for order in owned:
            self._request("DELETE", "/fapi/v1/order", params={"symbol": order["symbol"], "orderId": order["orderId"]})
        remaining = self._open_orders()
        positions = self._nonzero_positions(self._request("GET", "/fapi/v2/positionRisk"))
        remaining_owned = [o for o in remaining if o.get("symbol") in symbols and self._owned(o, owner_token)]
        return {
            "status": "PASS" if not remaining and not positions else "FAIL_CLOSED_INCIDENT",
            "owner_token": owner_token,
            "canceled_open_orders": len(owned),
            "remaining_open_orders": len(remaining),
            "remaining_owned_orders": len(remaining_owned),
            "nonzero_positions": len(positions),
        }

    def readback(self, *, symbols: Sequence[str], governor: SharedRequestGovernor) -> Mapping[str, Any]:
        orders = self._open_orders()
        positions = self._nonzero_positions(self._request("GET", "/fapi/v2/positionRisk"))
        return {
            "open_orders": len(orders),
            "nonzero_positions": len(positions),
            "symbols": list(symbols),
        }

    def quarantine(self, *, reason: str) -> None:
        if not reason:
            raise ValueError("quarantine reason is required")
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            state = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError("quarantine state is unreadable") from error
        if not isinstance(state, dict):
            raise RuntimeError("quarantine state is invalid")
        state.update({"manual_blocked": True, "order_phase_authorized": False, "quarantine_reason": reason, "quarantined_at": int(time.time())})
        self.state_path.write_text(json.dumps(state, sort_keys=True) + "\n")


class FormalMultisymbolLifecycleRunner:
    """LifecycleRunner adapter for the existing rc4 formal multisymbol runner."""

    def __init__(self, execute: Callable[..., Mapping[str, Any]] | None = None, *, script: str | Path | None = None) -> None:
        self.execute = execute or self._subprocess_execute
        self.script = Path(script) if script else Path(__file__).with_name("nt_rc4_formal_testnet_multisymbol.py")

    def run_round(self, *, owner_token: str, symbols: Sequence[str], quantities: Mapping[str, str]) -> Mapping[str, Any]:
        if not owner_token:
            raise ValueError("lifecycle owner token is required")
        if set(symbols) != set(quantities):
            raise ValueError("runner requires explicit quantity for every symbol")
        # Exactly one invocation: failures propagate and are never retried.
        return self.execute(owner_token=owner_token, symbols=tuple(symbols), quantities=dict(quantities))

    def _subprocess_execute(self, *, owner_token: str, symbols: Sequence[str], quantities: Mapping[str, str]) -> Mapping[str, Any]:
        lifecycle_id = uuid.uuid4().hex[:4]
        env = os.environ.copy()
        env.update({
            "LATTICE_OWNER_TOKEN": owner_token,
            "LATTICE_LIFECYCLE_ID": lifecycle_id,
            "LATTICE_TESTNET_SYMBOLS": ",".join(symbols),
            "LATTICE_TESTNET_ENTRY_QTY_MAP": ",".join(f"{s}={quantities[s]}" for s in symbols),
        })
        completed = subprocess.run([sys.executable, str(self.script)], env=env, text=True, capture_output=True, check=False)
        result = {
            "status": "PASS" if completed.returncode == 0 else "FAIL",
            "runner": str(self.script),
            "exit_code": completed.returncode,
            "stdout": completed.stdout[-12000:],
            "stderr": completed.stderr[-12000:],
        }
        from scripts.testnet_week_supervisor import classify_runner_output
        markers = classify_runner_output(completed.stdout, completed.stderr)
        if completed.returncode != 0 or markers:
            result["status"] = "FAIL"
            reason = "FAIL_CLOSED_RUNNER_OUTPUT: " + ", ".join(markers) if markers else "runner exit code was non-zero"
            raise RuntimeError(reason + " " + json.dumps(result, sort_keys=True))
        return result
