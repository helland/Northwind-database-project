"""Model fields for the Northwind tables."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models

CENT = Decimal("0.01")


def to_cents(amount: Decimal) -> Decimal:
    """Round an amount to whole cents, with half a cent going up."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class PriceField(models.DecimalField):
    """
    An amount of money.

    Northwind stores prices as ``real``, and PostgreSQL hands those over as floats. This field
    turns them into exact decimals.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("max_digits", 10)
        kwargs.setdefault("decimal_places", 2)
        super().__init__(*args, **kwargs)

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Decimal | None:
        return None if value is None else to_cents(Decimal(str(value)))
