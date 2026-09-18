from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class _PendingObservation:
    instrument: str
    signal_name: str
    signal_value: float
    side: str
    sequence: int
    event_ts_ns: int
    entry_mid: float
    horizon_ms: int


class FutureMidShadowTracker:
    """In-memory future-mid labels, isolated by instrument and horizon."""

    def __init__(self, instruments: tuple[str, ...] | list[str], *, horizons_ms: tuple[int, ...] | list[int]) -> None:
        if not instruments or len(set(instruments)) != len(instruments):
            raise ValueError("instruments must be non-empty and unique")
        if not horizons_ms or any(horizon <= 0 for horizon in horizons_ms):
            raise ValueError("horizons must be positive")
        if len(set(horizons_ms)) != len(horizons_ms):
            raise ValueError("horizons must be unique")
        self._instruments = frozenset(instruments)
        self._horizons_ms = tuple(horizons_ms)
        self._pending: dict[str, list[_PendingObservation]] = {instrument: [] for instrument in instruments}
        self._last_signal_sequence: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_quote_sequence: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_signal_ts_ns: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_quote_ts_ns: dict[str, int | None] = {instrument: None for instrument in instruments}

    def _check_instrument(self, instrument: str) -> None:
        if instrument not in self._instruments:
            raise ValueError("unknown instrument")

    @staticmethod
    def _check_mid(value: float, label: str) -> None:
        if not isfinite(value) or value <= 0.0:
            raise ValueError(f"{label} must be positive and finite")

    def observe_signal(
        self,
        instrument: str,
        *,
        signal_name: str,
        signal_value: float,
        side: str,
        sequence: int,
        event_ts_ns: int,
        entry_mid: float,
    ) -> None:
        self._check_instrument(instrument)
        if not signal_name:
            raise ValueError("signal name must not be empty")
        if not isfinite(signal_value):
            raise ValueError("signal value must be finite")
        if side not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        if sequence < 1 or event_ts_ns < 0:
            raise ValueError("event sequence and timestamp must be valid")
        self._check_mid(entry_mid, "entry mid")
        prior_sequence = self._last_signal_sequence[instrument]
        prior_ts_ns = self._last_signal_ts_ns[instrument]
        if prior_sequence is not None and sequence <= prior_sequence:
            raise ValueError("signal sequence must be monotonic")
        if prior_ts_ns is not None and event_ts_ns < prior_ts_ns:
            raise ValueError("signal timestamp must be monotonic")
        self._last_signal_sequence[instrument] = sequence
        self._last_signal_ts_ns[instrument] = event_ts_ns
        for horizon_ms in self._horizons_ms:
            self._pending[instrument].append(
                _PendingObservation(
                    instrument, signal_name, signal_value, side, sequence,
                    event_ts_ns, entry_mid, horizon_ms,
                )
            )

    def on_quote(self, instrument: str, *, sequence: int, event_ts_ns: int, mid: float) -> list[dict[str, object]]:
        self._check_instrument(instrument)
        if sequence < 1 or event_ts_ns < 0:
            raise ValueError("quote sequence and timestamp must be valid")
        self._check_mid(mid, "quote mid")
        prior_sequence = self._last_quote_sequence[instrument]
        prior_ts_ns = self._last_quote_ts_ns[instrument]
        if prior_sequence is not None and sequence <= prior_sequence:
            raise ValueError("quote sequence must be monotonic")
        if prior_ts_ns is not None and event_ts_ns < prior_ts_ns:
            raise ValueError("quote timestamp must be monotonic")
        self._last_quote_sequence[instrument] = sequence
        self._last_quote_ts_ns[instrument] = event_ts_ns
        resolved: list[dict[str, object]] = []
        remaining: list[_PendingObservation] = []
        for observation in self._pending[instrument]:
            target_ts_ns = observation.event_ts_ns + observation.horizon_ms * 1_000_000
            if event_ts_ns < target_ts_ns:
                remaining.append(observation)
                continue
            move = mid - observation.entry_mid if observation.side == "BUY" else observation.entry_mid - mid
            markout = move / observation.entry_mid * 10_000.0
            if not isfinite(markout):
                raise ValueError("directional markout must be finite")
            resolved.append({
                "instrument": observation.instrument,
                "signal_name": observation.signal_name,
                "signal_value": observation.signal_value,
                "side": observation.side,
                "signal_sequence": observation.sequence,
                "signal_ts_ns": observation.event_ts_ns,
                "horizon_ms": observation.horizon_ms,
                "entry_mid": observation.entry_mid,
                "horizon_mid": mid,
                "directional_markout_bps": markout,
                "evidence_status": "SHADOW_ONLY",
                "affects_default_quote": False,
            })
        self._pending[instrument] = remaining
        return resolved

    def pending_count(self, instrument: str | None = None) -> int:
        if instrument is not None:
            self._check_instrument(instrument)
            return len({observation.sequence for observation in self._pending[instrument]})
        return sum(
            len({observation.sequence for observation in items})
            for items in self._pending.values()
        )
