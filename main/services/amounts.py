"""
Amounts of money in SQL.

Northwind stores prices and discounts as ``real``, which is approximate. These expressions make
them exact first and round every order line to whole cents, the way an invoice does. That is why
the order pages and the statistics agree. ``OrderDetail.line_total`` is the same rule in Python.

``lines`` is the path from the model a query starts at to its order lines, such as ``details__``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, F, Sum, Value
from django.db.models.functions import Cast, Coalesce, Round

AMOUNT = DecimalField(max_digits=14, decimal_places=2)
PRICE = DecimalField(max_digits=10, decimal_places=2)
DISCOUNT = DecimalField(max_digits=5, decimal_places=4)


def full_line_total(lines: str = "") -> Round:
    """What an order line would cost without its discount."""
    price = Cast(F(f"{lines}unit_price"), PRICE)
    return Round(price * F(f"{lines}quantity"), precision=2, output_field=AMOUNT)


def line_total(lines: str = "") -> Round:
    """What an order line costs after its discount."""
    price = Cast(F(f"{lines}unit_price"), PRICE)
    price_share = 1 - Cast(F(f"{lines}discount"), DISCOUNT)
    return Round(price * F(f"{lines}quantity") * price_share, precision=2, output_field=AMOUNT)


def total(amount: Any, **options: Any) -> Coalesce:
    """Sum of an amount, zero when there is nothing to add up."""
    return Coalesce(Sum(amount, **options), Value(Decimal(0)), output_field=AMOUNT)
