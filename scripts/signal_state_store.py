from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class SignalState:
    sequence: int
    ofi: float
    queue_pressure: float
    realized_volatility: float


class SignalStateStore:
    """Per-instrument signal state with monotonic sequence fail-closed updates."""

    def __init__(self, instruments: tuple[str, ...] | list[str]) -> None:
        if not instruments or len(set(instruments)) != len(instruments):
            raise ValueError("instruments must be non-empty and unique")
        self._states: dict[str, SignalState] = {}
        self._instruments = frozenset(instruments)

    def update(self, instrument: str, sequence: int, *, ofi: float, queue_pressure: float, realized_volatility: float) -> None:
        if instrument not in self._instruments:
            raise ValueError("unknown instrument")
        values = (ofi, queue_pressure, realized_volatility)
        if sequence < 1 or any(isinstance(value, bool) or not isfinite(value) for value in values):
            raise ValueError("invalid signal state")
        prior = self._states.get(instrument)
        if prior is not None and sequence <= prior.sequence:
            raise ValueError("non-monotonic instrument sequence")
        self._states[instrument] = SignalState(sequence, ofi, queue_pressure, realized_volatility)

    def get(self, instrument: str) -> SignalState | None:
        if instrument not in self._instruments:
            raise ValueError("unknown instrument")
        return self._states.get(instrument)

    def all_ready(self) -> bool:
        return self._instruments == self._states.keys()
