"""Bounded immutable NT projection, never an independently updated book."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class NativeBookProjection:
    snapshot: dict
    instrument_id: object = None

    def midpoint(self):
        value = self.snapshot['midpoint']
        return None if value is None else Decimal(str(value))

    def best_bid_price(self):
        return self.snapshot['best_bid']

    def best_ask_price(self):
        return self.snapshot['best_ask']


def read_native_book(cache, instrument_id, depth=100):
    row = cache.order_book_snapshot(instrument_id, depth)
    return None if row is None else NativeBookProjection(row, instrument_id)
