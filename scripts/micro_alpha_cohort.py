from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class _Pair:
    instrument: str
    sequence: int
    event_ts_ns: int
    entry_mid: float
    horizon_ms: int
    baseline_value: float
    candidate_value: float
    baseline_reservation: float
    candidate_reservation: float
    side: str


class FrozenShadowCohort:
    """Paired baseline/candidate future-mid observations on one event stream."""

    def __init__(self, instruments: tuple[str, ...] | list[str], *, horizons_ms: tuple[int, ...] | list[int]) -> None:
        if not instruments or len(set(instruments)) != len(instruments):
            raise ValueError("instruments must be non-empty and unique")
        if not horizons_ms or any(horizon <= 0 for horizon in horizons_ms) or len(set(horizons_ms)) != len(horizons_ms):
            raise ValueError("horizons must be positive and unique")
        self._instruments = frozenset(instruments)
        self._horizons_ms = tuple(horizons_ms)
        self._pending: dict[str, list[_Pair]] = {instrument: [] for instrument in instruments}
        self._last_signal_sequence: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_quote_sequence: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_signal_ts_ns: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._last_quote_ts_ns: dict[str, int | None] = {instrument: None for instrument in instruments}
        self._resolved: list[dict[str, object]] = []

    def _check_instrument(self, instrument: str) -> None:
        if instrument not in self._instruments:
            raise ValueError("unknown instrument")

    @staticmethod
    def _check_finite(value: float, label: str) -> None:
        if not isfinite(value):
            raise ValueError(f"{label} must be finite")

    def observe(
        self, instrument: str, *, sequence: int, event_ts_ns: int, entry_mid: float,
        baseline_value: float, candidate_value: float,
        baseline_side: str, candidate_side: str,
        baseline_reservation: float | None = None, candidate_reservation: float | None = None,
    ) -> None:
        self._check_instrument(instrument)
        if sequence < 1 or event_ts_ns < 0:
            raise ValueError("event sequence and timestamp must be valid")
        if entry_mid <= 0.0 or not isfinite(entry_mid):
            raise ValueError("entry mid must be positive and finite")
        self._check_finite(baseline_value, "baseline value")
        self._check_finite(candidate_value, "candidate value")
        baseline_reservation = entry_mid if baseline_reservation is None else baseline_reservation
        candidate_reservation = entry_mid if candidate_reservation is None else candidate_reservation
        self._check_finite(baseline_reservation, "baseline reservation")
        self._check_finite(candidate_reservation, "candidate reservation")
        if baseline_side not in {"BUY", "SELL"} or candidate_side not in {"BUY", "SELL"}:
            raise ValueError("sides must be BUY or SELL")
        if baseline_side != candidate_side:
            raise ValueError("baseline and candidate must use the same side")
        prior_sequence = self._last_signal_sequence[instrument]
        prior_ts_ns = self._last_signal_ts_ns[instrument]
        if prior_sequence is not None and sequence <= prior_sequence:
            raise ValueError("event sequence must be monotonic")
        if prior_ts_ns is not None and event_ts_ns < prior_ts_ns:
            raise ValueError("event timestamp must be monotonic")
        self._last_signal_sequence[instrument] = sequence
        self._last_signal_ts_ns[instrument] = event_ts_ns
        for horizon_ms in self._horizons_ms:
            self._pending[instrument].append(_Pair(
                instrument, sequence, event_ts_ns, entry_mid, horizon_ms,
                baseline_value, candidate_value, baseline_reservation,
                candidate_reservation, baseline_side,
            ))

    def on_quote(self, instrument: str, *, sequence: int, event_ts_ns: int, mid: float) -> list[dict[str, object]]:
        self._check_instrument(instrument)
        if sequence < 1 or event_ts_ns < 0:
            raise ValueError("quote sequence and timestamp must be valid")
        if mid <= 0.0 or not isfinite(mid):
            raise ValueError("quote mid must be positive and finite")
        prior_sequence = self._last_quote_sequence[instrument]
        prior_ts_ns = self._last_quote_ts_ns[instrument]
        if prior_sequence is not None and sequence <= prior_sequence:
            raise ValueError("event sequence must be monotonic")
        if prior_ts_ns is not None and event_ts_ns < prior_ts_ns:
            raise ValueError("event timestamp must be monotonic")
        self._last_quote_sequence[instrument] = sequence
        self._last_quote_ts_ns[instrument] = event_ts_ns
        resolved = []
        remaining = []
        for pair in self._pending[instrument]:
            if event_ts_ns < pair.event_ts_ns + pair.horizon_ms * 1_000_000:
                remaining.append(pair)
                continue
            for variant, value in (("baseline", pair.baseline_value), ("candidate", pair.candidate_value)):
                move = mid - pair.entry_mid if pair.side == "BUY" else pair.entry_mid - mid
                result = {
                    "instrument": pair.instrument,
                    "variant": variant,
                    "signal_value": value,
                    "signal_sequence": pair.sequence,
                    "signal_ts_ns": pair.event_ts_ns,
                    "horizon_ms": pair.horizon_ms,
                    "entry_mid": pair.entry_mid,
                    "horizon_mid": mid,
                    "side": pair.side,
                    "directional_markout_bps": move / pair.entry_mid * 10_000.0,
                    "reservation_price": pair.baseline_reservation if variant == "baseline" else pair.candidate_reservation,
                    "reservation_delta_vs_baseline": 0.0 if variant == "baseline" else pair.candidate_reservation - pair.baseline_reservation,
                    "evidence_status": "SHADOW_ONLY",
                    "same_event_stream": True,
                    "affects_default_quote": False,
                }
                resolved.append(result)
                self._resolved.append(result)
        self._pending[instrument] = remaining
        return resolved

    def summary(self) -> dict[str, object]:
        grouped: dict[str, list[float]] = defaultdict(list)
        reservation_deltas: list[float] = []
        for result in self._resolved:
            grouped[str(result["variant"])].append(float(result["directional_markout_bps"]))
            if str(result["variant"]) == "candidate":
                reservation_deltas.append(float(result["reservation_delta_vs_baseline"]))
        by_variant = {
            variant: {"count": len(values), "mean_directional_markout_bps": sum(values) / len(values)}
            for variant, values in sorted(grouped.items())
        }
        counts = [item["count"] for item in by_variant.values()]
        paired = min(counts) if counts else 0
        return {
            "paired_observations": paired,
            "by_variant": by_variant,
            "mean_candidate_reservation_delta": sum(reservation_deltas) / len(reservation_deltas) if reservation_deltas else 0.0,
            "candidate_reservation_delta_count": len(reservation_deltas),
            "promotion_status": "RESEARCH_ONLY",
            "affects_default_quote": False,
        }

    def pending_count(self) -> int:
        return sum(len(items) for items in self._pending.values())
