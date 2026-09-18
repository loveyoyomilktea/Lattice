"""Shared Binance REST IP-rate-limit safety guard.

No retry is performed for HTTP 429/418. A cooldown is persisted locally and
shared by all Project Lattice runners on this host/IP.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import fcntl

DEFAULT_STATE = Path(__file__).resolve().parents[1] / "evidence" / "binance-rest-cooldown.json"


class BinanceRateLimitBlocked(RuntimeError):
    """The Binance IP must remain fail-closed until cooldown expires."""


class RequestBudget:
    """Finite request budget owned by one bounded recovery process."""

    def __init__(self, maximum: int) -> None:
        if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 1:
            raise ValueError("request budget must be a positive integer")
        self.maximum = maximum
        self.used = 0
        self.categories: dict[str, int] = {}
        self._lock = threading.Lock()

    def consume(self, category: str = "unclassified") -> None:
        with self._lock:
            if self.used >= self.maximum:
                raise BinanceRateLimitBlocked(
                    f"Binance REST request budget exhausted ({self.maximum})"
                )
            self.used += 1
            self.categories[category] = self.categories.get(category, 0) + 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "configured": self.maximum,
                "used": self.used,
                "remaining": self.maximum - self.used,
                "categories": dict(sorted(self.categories.items())),
            }


DEFAULT_REQUEST_BUDGET = RequestBudget(
    int(os.environ.get("LATTICE_BINANCE_REQUEST_BUDGET", "20"))
)

ENDPOINT_WEIGHTS = {
    "signed:GET:/fapi/v1/openOrders": 1,
    "signed:GET:/fapi/v2/positionRisk": 5,
    "signed:GET:/fapi/v2/account": 5,
    "signed:GET:/fapi/v1/positionSide/dual": 1,
    "signed:DELETE:/fapi/v1/order": 1,
    "signed:POST:/fapi/v1/order": 1,
    "public:GET:/fapi/v1/exchangeInfo": 1,
    "public:GET:/fapi/v1/depth": 5,
}


def endpoint_weight(category: str) -> int:
    try:
        return ENDPOINT_WEIGHTS[category]
    except KeyError as error:
        raise BinanceRateLimitBlocked(f"unknown Binance endpoint weight: {category}") from error


class SharedRequestGovernor:
    """Cross-process, persisted request-weight and quarantine governor."""

    def __init__(
        self,
        path: str | Path,
        *,
        max_weight: int = 1200,
        window_seconds: int = 60,
        minimum_interval: float = 0.5,
    ) -> None:
        if max_weight < 1 or window_seconds < 1 or minimum_interval < 0:
            raise ValueError("invalid shared governor limits")
        self.path = Path(path)
        self.max_weight = max_weight
        self.window_seconds = window_seconds
        self.minimum_interval = minimum_interval

    @property
    def lock_path(self) -> Path:
        return self.path.with_suffix(self.path.suffix + ".lock")

    def _read(self) -> dict[str, object]:
        try:
            value = json.loads(self.path.read_text())
        except (FileNotFoundError, OSError, json.JSONDecodeError) as error:
            if self.path.exists():
                raise BinanceRateLimitBlocked("shared request governor state is unreadable") from error
            return {}
        if not isinstance(value, dict):
            raise BinanceRateLimitBlocked("shared request governor state is invalid")
        return value

    def _write(self, state: dict[str, object]) -> None:
        _write_state(self.path, state)

    def acquire(self, category: str, *, weight: int = 1, now: float | None = None) -> None:
        if isinstance(weight, bool) or not isinstance(weight, int) or weight < 1:
            raise ValueError("request weight must be a positive integer")
        current = time.time() if now is None else now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = self._read()
            quarantine_until = float(str(state.get("quarantine_until", 0) or 0))
            if quarantine_until > current:
                raise BinanceRateLimitBlocked("shared Binance request quarantine is active")
            window_start = float(str(state.get("window_start", 0) or 0))
            if current - window_start >= self.window_seconds or window_start <= 0:
                state = {"window_start": current, "used_weight": 0, "categories": {}}
            used = int(state.get("used_weight", 0) or 0)
            if used + weight > self.max_weight:
                raise BinanceRateLimitBlocked(
                    f"shared request weight budget exhausted ({self.max_weight})"
                )
            last = float(str(state.get("last_request_at", 0) or 0))
            delay = self.minimum_interval - (current - last)
            if delay > 0:
                time.sleep(delay)
                current = time.time()
            categories = state.setdefault("categories", {})
            if not isinstance(categories, dict):
                raise BinanceRateLimitBlocked("shared request governor categories are invalid")
            categories[category] = int(categories.get(category, 0) or 0) + 1
            state.update({
                "version": 1,
                "window_start": state.get("window_start", current),
                "used_weight": used + weight,
                "last_request_at": current,
            })
            self._write(state)
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def quarantine(self, *, status: int, cooldown_until: float, now: float | None = None) -> None:
        current = time.time() if now is None else now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = self._read()
            state.update({
                "version": 1,
                "quarantine_status": status,
                "quarantine_until": int(cooldown_until),
                "quarantined_at": int(current),
            })
            self._write(state)
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _governor_path(state_path: str | Path | None = None) -> Path:
    base = _state_path(state_path)
    return base.with_name("binance-rest-governor.json")


class SharedReadbackCoordinator:
    """Cross-process single-flight cache; loader runs under the resource lock."""

    def __init__(self, path: str | Path, *, ttl_seconds: float = 0.25) -> None:
        if ttl_seconds < 0:
            raise ValueError("readback TTL must not be negative")
        self.path = Path(path)
        self.ttl_seconds = ttl_seconds

    def get(self, key: str, loader, *, now: float | None = None):
        current = time.time() if now is None else now
        lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = _read_state(self.path)
            if self.path.exists() and not state:
                try:
                    raw = self.path.read_text()
                    if raw.strip() not in ("", "{}"):
                        raise BinanceRateLimitBlocked("readback coordinator state is unreadable")
                except OSError as error:
                    raise BinanceRateLimitBlocked("readback coordinator state is unreadable") from error
            cached = state.get(key)
            if isinstance(cached, dict) and current - float(cached.get("stored_at", 0)) <= self.ttl_seconds:
                return cached.get("value")
            value = loader()
            state[key] = {"stored_at": current, "value": value}
            _write_state(self.path, state)
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            return value

    def invalidate(self, key: str) -> None:
        lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            state = _read_state(self.path)
            if self.path.exists() and not state:
                raise BinanceRateLimitBlocked("readback coordinator state is unreadable")
            state.pop(key, None)
            _write_state(self.path, state)
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _state_path(path: str | Path | None = None) -> Path:
    return Path(path or os.environ.get("LATTICE_BINANCE_COOLDOWN_FILE", DEFAULT_STATE))


def _read_state(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def _write_state(path: Path, state: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, sort_keys=True) + "\n")
    os.chmod(temporary, 0o600)
    temporary.replace(path)


def ensure_not_blocked(path: str | Path | None = None, now: float | None = None) -> None:
    state_path = _state_path(path)
    state = _read_state(state_path)
    if state.get("manual_blocked") is True:
        raise BinanceRateLimitBlocked("Binance REST manual quarantine is active; explicit operator clearance required")
    until = float(str(state.get("cooldown_until", 0) or 0))
    current = time.time() if now is None else now
    if until > current:
        raise BinanceRateLimitBlocked(
            f"Binance REST cooldown active until epoch {int(until)}; refusing request"
        )


def _acquire_request_slot(path: str | Path | None = None, minimum_interval: float = 0.5) -> None:
    state_path = _state_path(path)
    lock_path = state_path.with_suffix(state_path.suffix + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        now = time.time()
        state = _read_state(state_path)
        if state.get("manual_blocked") is True:
            raise BinanceRateLimitBlocked("Binance REST manual quarantine is active; explicit operator clearance required")
        until = float(str(state.get("cooldown_until", 0) or 0))
        if until > now:
            raise BinanceRateLimitBlocked(
                f"Binance REST cooldown active until epoch {int(until)}; refusing request"
            )
        last = float(str(state.get("last_request_at", 0) or 0))
        delay = minimum_interval - (now - last)
        if delay > 0:
            time.sleep(delay)
            now = time.time()
        state["last_request_at"] = now
        _write_state(state_path, state)
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _retry_after_seconds(error: urllib.error.HTTPError, body: bytes, now: float) -> int:
    header = error.headers.get("Retry-After") if error.headers else None
    values: list[float] = []
    if header:
        try:
            values.append(float(header))
        except ValueError:
            pass
    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
        retry_after = payload.get("retryAfter")
        if retry_after is None and isinstance(payload.get("data"), dict):
            retry_after = payload["data"].get("retryAfter")
        if retry_after is not None:
            retry_value = float(retry_after)
            values.append(max(0.0, retry_value / 1000.0 - now) if retry_value > 10_000_000_000 else retry_value)
    except (ValueError, TypeError, json.JSONDecodeError):
        pass
    if values:
        return max(1, int(max(values)))
    # Conservative fail-closed fallback for a 418 without retry metadata.
    return 3 * 24 * 60 * 60 if error.code == 418 else 60


def record_http_limit(error: urllib.error.HTTPError, path: str | Path | None = None) -> None:
    if error.code not in (418, 429):
        raise error
    now = time.time()
    try:
        body = error.read()
    except OSError:
        body = b""
    cooldown_seconds = _retry_after_seconds(error, body, now)
    state_path = _state_path(path)
    state = _read_state(state_path)
    state.update({
        "status": error.code,
        "cooldown_until": int(now + cooldown_seconds),
        "recorded_at": int(now),
        "retry_after_seconds": cooldown_seconds,
        "reason": "Binance HTTP 418/429; no automatic retry",
    })
    _write_state(state_path, state)
    raise BinanceRateLimitBlocked(
        f"Binance HTTP {error.code}; cooldown persisted for {cooldown_seconds}s; refusing retry"
    ) from error


def safe_urlopen(
    request: urllib.request.Request,
    timeout: float = 20,
    *,
    budget: RequestBudget | None = None,
    state_path: str | Path | None = None,
    category: str = "unclassified",
    governor: SharedRequestGovernor | None = None,
    transport=None,
):
    """Open one REST request through local and shared fail-closed guards."""
    ensure_not_blocked(state_path)
    local_budget = budget or DEFAULT_REQUEST_BUDGET
    local_budget.consume(category)
    shared = governor or SharedRequestGovernor(
        _governor_path(state_path),
        max_weight=int(os.environ.get("LATTICE_BINANCE_GLOBAL_WEIGHT_BUDGET", "1200")),
        window_seconds=int(os.environ.get("LATTICE_BINANCE_GLOBAL_WEIGHT_WINDOW", "60")),
        minimum_interval=float(os.environ.get("LATTICE_BINANCE_GLOBAL_MIN_INTERVAL", "0.5")),
    )
    shared.acquire(category, weight=endpoint_weight(category))
    try:
        opener = transport or urllib.request.urlopen
        return opener(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code in (418, 429):
            try:
                record_http_limit(error, state_path)
            except BinanceRateLimitBlocked:
                state = _read_state(_state_path(state_path))
                shared.quarantine(
                    status=error.code,
                    cooldown_until=float(state.get("cooldown_until", time.time())),
                )
                raise
        raise
