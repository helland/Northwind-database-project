"""
Buying from suppliers: placing a purchase, receiving its goods and cancelling the rest.

``Product.units_on_order`` always equals the units that open purchases still have to bring.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q, QuerySet, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from main.models import Origin, Product, Supplier

from ..models import MovementReason, Purchase, PurchaseLine
from . import ledger

# Northwind doesn't say how long its suppliers take
USUAL_DELIVERY_TIME = timedelta(weeks=2)

OPEN = Q(closed_on=None)


class PurchaseNotOpen(Exception):
    """Nothing more is coming, because the purchase is complete, cancelled or not there."""


class MoreThanOrdered(Exception):
    """More units came in than are still to come. ``outstanding`` has the units per product id."""

    def __init__(self, outstanding: dict[int, int]) -> None:
        super().__init__(f"More than ordered of products {sorted(outstanding)}")
        self.outstanding = outstanding


def is_overdue() -> Q:
    """Condition for the purchases that should have come in before today."""
    return OPEN & Q(expected_on__lt=timezone.localdate())


def get_all_purchases() -> QuerySet[Purchase]:
    """Purchases with their supplier and the units ordered and received, newest first."""
    return (
        Purchase.objects.select_related("supplier", "placed_by")
        .annotate(
            units=Coalesce(Sum("lines__quantity"), 0),
            units_received=Coalesce(Sum("lines__received"), 0),
        )
        .order_by("-ordered_on", "-pk")
    )


def count_purchases() -> dict[str, int]:
    """How many purchases there are, and how many of them are open or overdue."""
    return Purchase.objects.aggregate(
        all=Count("pk"),
        open=Count("pk", filter=OPEN),
        overdue=Count("pk", filter=is_overdue()),
    )


def get_lines(purchase: Purchase) -> list[PurchaseLine]:
    """The products of a purchase."""
    return list(purchase.lines.select_related("product", "purchase").order_by("product_id"))


def get_incoming(product: Product) -> QuerySet[PurchaseLine]:
    """What open purchases still have to bring of a product, the first to come in first."""
    lines = product.purchase_lines.filter(purchase__closed_on=None)
    return lines.select_related("purchase").order_by("purchase__expected_on", "purchase_id")


@transaction.atomic
def place_purchase(
    *,
    supplier: Supplier,
    quantities: Mapping[int, int],
    expected_on: date,
    origin: Origin,
    placed_by: User | None = None,
    on: date | None = None,
) -> Purchase:
    """Order products from a supplier. ``quantities`` has the units per product id."""
    _change_units_on_order(quantities)
    purchase = Purchase.objects.create(
        supplier=supplier,
        origin=origin,
        placed_by=placed_by,
        ordered_on=on or timezone.localdate(),
        expected_on=expected_on,
    )
    PurchaseLine.objects.bulk_create(
        PurchaseLine(purchase=purchase, product_id=product_id, quantity=quantity)
        for product_id, quantity in quantities.items()
    )
    return purchase


@transaction.atomic
def receive_goods(
    purchase_id: int,
    quantities: Mapping[int, int],
    *,
    received_by: User | None = None,
    on: date | None = None,
) -> Purchase:
    """Put goods that came in on the shelf. The purchase closes when nothing is left to come."""
    purchase = _lock_open_purchase(purchase_id)
    on = on or timezone.localdate()
    lines = get_lines(purchase)
    outstanding = {line.product_id: line.quantity - line.received for line in lines}
    too_many = {
        product_id: outstanding[product_id]
        for product_id, units in quantities.items()
        if units > outstanding[product_id]
    }
    if too_many:
        raise MoreThanOrdered(too_many)
    for line in lines:
        line.received += quantities.get(line.product_id, 0)
    PurchaseLine.objects.bulk_update(lines, ["received"])
    _change_units_on_order({product_id: -units for product_id, units in quantities.items()})
    ledger.move(
        quantities,
        reason=MovementReason.RECEIVED,
        on=on,
        moved_by=received_by,
        purchase=purchase,
    )
    if all(line.received == line.quantity for line in lines):
        purchase.closed_on = on
        purchase.save(update_fields=["closed_on"])
    return purchase


@transaction.atomic
def cancel_purchase(purchase_id: int) -> None:
    """Stop waiting for whatever has not come in yet."""
    purchase = _lock_open_purchase(purchase_id)
    _change_units_on_order(
        {line.product_id: line.received - line.quantity for line in get_lines(purchase)}
    )
    purchase.closed_on = timezone.localdate()
    purchase.is_cancelled = True
    purchase.save(update_fields=["closed_on", "is_cancelled"])


def _lock_open_purchase(purchase_id: int) -> Purchase:
    """The purchase, locked so that the same goods can't come in twice."""
    purchase = Purchase.objects.select_for_update().filter(OPEN, pk=purchase_id).first()
    if purchase is None:
        raise PurchaseNotOpen
    return purchase


def _change_units_on_order(changes: Mapping[int, int]) -> None:
    products = ledger.lock_products(changes)
    for product_id, product in products.items():
        product.units_on_order = (product.units_on_order or 0) + changes[product_id]
    Product.objects.bulk_update(products.values(), ["units_on_order"])
