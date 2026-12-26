"""
Orders: the list, one order with its lines, and placing, shipping and cancelling orders.

The site only ever changes orders that were placed on it. Those have a ``PlacedOrder``, so they can
be told apart from Northwind's own orders and removed again.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection, transaction
from django.db.models import Count, F, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from ..models import (
    Customer,
    Employee,
    Order,
    OrderDetail,
    PlacedOrder,
    Product,
    Shipper,
)
from .amounts import AMOUNT, line_total, total

OPEN = Q(shipped_date__isnull=True)
SHIPPED_LATE = Q(shipped_date__gt=F("required_date"))


@dataclass(frozen=True)
class NewLine:
    """One product on an order that is about to be placed."""

    product_id: int
    quantity: int
    discount: Decimal = Decimal(0)


class NotEnoughStock(Exception):
    """An order asks for more than there is. ``in_stock`` has the units left per product id."""

    def __init__(self, in_stock: dict[int, int]) -> None:
        super().__init__(f"Not enough stock of products {sorted(in_stock)}")
        self.in_stock = in_stock


class OrderNotOpen(Exception):
    """The order was not placed on this site, was cancelled, or has already been shipped."""


def get_all_orders() -> QuerySet[Order]:
    """Orders with their value and with customer, employee and shipper pre-loaded, newest first."""
    lines = OrderDetail.objects.filter(order=OuterRef("pk")).order_by().values("order")
    value = lines.annotate(value=total(line_total())).values("value")
    return (
        Order.objects.select_related("customer", "employee", "ship_via")
        .annotate(value=Coalesce(Subquery(value), Decimal(0), output_field=AMOUNT))
        .order_by("-order_date", "-order_id")
    )


def count_orders() -> dict[str, int]:
    """How many orders there are, and how many of them are open or were shipped late."""
    return Order.objects.aggregate(
        all=Count("order_id"),
        open=Count("order_id", filter=OPEN),
        shipped_late=Count("order_id", filter=SHIPPED_LATE),
    )


def get_order_lines() -> QuerySet[OrderDetail]:
    """Order lines with their order, customer and product pre-loaded."""
    return OrderDetail.objects.select_related("order__customer", "product").order_by(
        "-order__order_date", "-order_id", "product_id"
    )


@transaction.atomic
def place_order(
    *,
    placed_by: User,
    customer: Customer,
    employee: Employee,
    shipper: Shipper,
    required_date: date,
    freight: Decimal,
    lines: Iterable[NewLine],
) -> Order:
    """Save a new order for today at today's prices, and take its products out of stock."""
    lines = list(lines)
    products = _take_out_of_stock(lines)
    order = Order.objects.create(
        order_id=_next_order_id(),
        customer=customer,
        employee=employee,
        order_date=timezone.localdate(),
        required_date=required_date,
        ship_via=shipper,
        freight=freight,
        ship_name=customer.company_name,
        ship_address=customer.address,
        ship_city=customer.city,
        ship_region=customer.region,
        ship_postal_code=customer.postal_code,
        ship_country=customer.country,
    )
    OrderDetail.objects.bulk_create(
        OrderDetail(
            order=order,
            product=products[line.product_id],
            unit_price=products[line.product_id].unit_price,
            quantity=line.quantity,
            discount=line.discount,
        )
        for line in lines
    )
    PlacedOrder.objects.create(order=order, placed_by=placed_by)
    return order


def _take_out_of_stock(lines: list[NewLine]) -> dict[int, Product]:
    """Lower the stock and return the products, locked so that nobody sells the same units twice."""
    products = {
        product.pk: product
        for product in Product.objects.select_for_update()
        .filter(pk__in=[line.product_id for line in lines])
        .order_by("pk")
    }
    too_few = {
        line.product_id: products[line.product_id].units_in_stock or 0
        for line in lines
        if line.quantity > (products[line.product_id].units_in_stock or 0)
    }
    if too_few:
        raise NotEnoughStock(too_few)
    for line in lines:
        products[line.product_id].units_in_stock -= line.quantity
    Product.objects.bulk_update(products.values(), ["units_in_stock"])
    return products


def _next_order_id() -> int:
    """The number after the highest one in use. Northwind's table doesn't number orders itself."""
    if connection.vendor == "postgresql":
        # The next order waits here until this one is saved, so both get their own number
        with connection.cursor() as cursor:
            cursor.execute("LOCK TABLE orders IN SHARE ROW EXCLUSIVE MODE")
    return (Order.objects.aggregate(highest=Max("order_id"))["highest"] or 0) + 1


@transaction.atomic
def ship_order(order_id: int) -> None:
    """Mark an open order as shipped today."""
    order = _lock_open_order(order_id).order
    order.shipped_date = timezone.localdate()
    order.save(update_fields=["shipped_date"])


@transaction.atomic
def cancel_order(order_id: int) -> None:
    """Remove an open order and put its products back in stock."""
    _remove(_lock_open_order(order_id))


@transaction.atomic
def remove_placed_orders() -> int:
    """Remove every order placed on this site, shipped or not, and return how many there were."""
    placements = list(PlacedOrder.objects.select_for_update())
    for placement in placements:
        _remove(placement)
    return len(placements)


def _lock_open_order(order_id: int) -> PlacedOrder:
    """The placed order, locked so that it can't be shipped and cancelled at the same time."""
    placement = PlacedOrder.objects.select_for_update().filter(pk=order_id).first()
    # The order itself is only read now that the lock is there. Joined into the query above it
    # could be the copy from before someone else's change.
    if placement is None or placement.order.shipped_date:
        raise OrderNotOpen
    return placement


def _remove(placement: PlacedOrder) -> None:
    lines = placement.order.details.order_by("product_id")
    for line in lines:
        Product.objects.filter(pk=line.product_id).update(
            units_in_stock=Coalesce("units_in_stock", 0) + line.quantity
        )
    lines.delete()
    placement.order.delete()
