"""Native scalar construction only; quotes and post-only admission stay upstream."""
from decimal import Decimal
from typing import Protocol

from nautilus_trader.model import Price, Quantity


class InstrumentScalars(Protocol):
    """The bound native Instrument scalar constructors."""

    def make_price(self, value: Decimal) -> Price: ...

    def make_qty(self, value: Decimal, round_down: bool = False) -> Quantity: ...


def native_price(instrument: InstrumentScalars, price: Decimal) -> Price:
    """Use native nearest rounding, not a hidden side-dependent tick adjustment.

    The parent owns directional quote prices; final post-only enforcement is native.
    """
    return instrument.make_price(price)


def native_quantity(
    instrument: InstrumentScalars, quantity: Decimal, *, round_down: bool,
) -> Quantity:
    """Delegate the caller's explicit rounding direction; never clamp quantity."""
    return instrument.make_qty(quantity, round_down=round_down)
