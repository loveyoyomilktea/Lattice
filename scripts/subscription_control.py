from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PreloadedSubscriptionRegistry:
    """Fail-closed registry for instruments already loaded by the adapter."""

    instruments: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.instruments or any(not isinstance(item, str) or not item for item in self.instruments):
            raise ValueError("preloaded instruments are invalid")
        if len(set(self.instruments)) != len(self.instruments):
            raise ValueError("preloaded instruments must be unique")
        self._subscriptions = {instrument: False for instrument in self.instruments}

    def is_subscribed(self, instrument: str) -> bool:
        return self._subscriptions.get(instrument, False)

    def subscribe(self, instrument: str) -> tuple[bool, str]:
        if instrument not in self._subscriptions:
            return False, "unknown_instrument"
        if self._subscriptions[instrument]:
            return False, "already_subscribed"
        self._subscriptions[instrument] = True
        return True, "subscribed"

    def unsubscribe(self, instrument: str) -> tuple[bool, str]:
        if instrument not in self._subscriptions:
            return False, "unknown_instrument"
        if not self._subscriptions[instrument]:
            return False, "not_subscribed"
        self._subscriptions[instrument] = False
        return True, "unsubscribed"

    def snapshot(self) -> tuple[tuple[str, ...], tuple[tuple[str, bool], ...]]:
        return self.instruments, tuple(sorted(self._subscriptions.items()))
