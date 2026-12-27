"""
The stock ledger.

``move`` is the only thing that changes the units in stock, and it writes a ``StockMovement`` for
every change. So the ledger always explains the difference between the stock at the start and now.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from main.models import Order, Product

from ..models import MovementReason, Purchase, StockMovement

# The largest number that fits in Northwind's columns for units
MAX_UNITS = 32_767


@dataclass(frozen=True)
class LedgerRow:
    """A change in the stock with the units there were after it."""

    movement: StockMovement
    stock: int

    @property
    def change(self) -> str:
        """The units with their sign."""
        return f"{self.movement.quantity:+,}"


class NotEnoughStock(Exception):
    """More units have to leave than there are. ``in_stock`` has the units left per product id."""

    def __init__(self, in_stock: dict[int, int]) -> None:
        super().__init__(f"Not enough stock of products {sorted(in_stock)}")
        self.in_stock = in_stock


class TooManyUnits(Exception):
    """The units of a product would no longer fit in Northwind's table."""


def lock_products(product_ids: Iterable[int]) -> dict[int, Product]:
    """The products by id, locked so that nobody sells the same units twice."""
    # Always in the same order, so that two transactions never wait for each other. A new quote or
    # list entry locks its products too, in any order, to be sure that they exist. ``no_key`` lets
    # it go ahead, because here only the units change.
    products = Product.objects.select_for_update(no_key=True).filter(pk__in=list(product_ids))
    return {product.pk: product for product in products.order_by("pk")}


@transaction.atomic
def move(
    changes: Mapping[int, int],
    *,
    reason: MovementReason,
    on: date,
    moved_by: User | None = None,
    order: Order | None = None,
    purchase: Purchase | None = None,
    note: str = "",
) -> None:
    """Change the units in stock and write down why. ``changes`` has the units per product id."""
    products = lock_products(changes)
    in_stock = {product_id: product.units_in_stock or 0 for product_id, product in products.items()}
    too_few = {
        product_id: units for product_id, units in in_stock.items() if units + changes[product_id] < 0
    }
    if too_few:
        raise NotEnoughStock(too_few)
    for product_id, product in products.items():
        product.units_in_stock = in_stock[product_id] + changes[product_id]
        if product.units_in_stock > MAX_UNITS:
            raise TooManyUnits
    Product.objects.bulk_update(products.values(), ["units_in_stock"])
    StockMovement.objects.bulk_create(
        StockMovement(
            product=products[product_id],
            moved_on=on,
            quantity=change,
            reason=reason,
            order=order,
            purchase=purchase,
            moved_by=moved_by,
            note=note,
        )
        for product_id, change in changes.items()
        if change
    )


@transaction.atomic
def count_stock(product_id: int, units: int, *, counted_by: User, note: str = "") -> int:
    """Set the stock to what was counted today, and return the difference with what it was."""
    product = lock_products([product_id])[product_id]
    difference = units - (product.units_in_stock or 0)
    move(
        {product_id: difference},
        reason=MovementReason.COUNTED,
        on=timezone.localdate(),
        moved_by=counted_by,
        note=note,
    )
    return difference


def get_spare_units(on: date) -> dict[int, int]:
    """The units per product id that can leave on a past day without a shortage on a later one."""
    products = Product.objects.values_list("pk", "units_in_stock")
    stock = {product_id: units or 0 for product_id, units in products}
    spare = dict(stock)
    later = StockMovement.objects.filter(moved_on__gt=on).order_by("-moved_on", "-pk")
    for product_id, change in later.values_list("product", "quantity"):
        stock[product_id] -= change
        spare[product_id] = min(spare[product_id], stock[product_id])
    return spare


def get_history(product: Product) -> list[LedgerRow]:
    """Every change in the stock of a product, the latest first."""
    rows = []
    stock = product.units_in_stock or 0
    movements = product.movements.select_related("order", "purchase", "moved_by")
    for movement in movements.order_by("-moved_on", "-pk"):
        rows.append(LedgerRow(movement, stock))
        stock -= movement.quantity
    return rows


def get_daily_stock(product: Product, days: int) -> list[dict[str, Any]]:
    """The units in stock at the end of each of the last days, the oldest first."""
    today = timezone.localdate()
    moved = dict(
        product.movements.filter(moved_on__gt=today - timedelta(days=days))
        .values_list("moved_on")
        .annotate(units=Sum("quantity"))
    )
    rows = []
    stock = product.units_in_stock or 0
    for days_ago in range(days):
        day = today - timedelta(days=days_ago)
        rows.append({"day": day, "stock": stock})
        stock -= moved.get(day, 0)
    return rows[::-1]
