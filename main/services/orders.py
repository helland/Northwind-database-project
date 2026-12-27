"""
Orders: the list, one order with its lines, and placing, shipping and cancelling orders.

People can only change orders that were placed on this site. Those have a ``PlacedOrder``, so they
can be told apart from Northwind's own orders and removed again.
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

from stock.models import MovementReason
from stock.services import ledger

from ..models import (
    CancelledOrder,
    Customer,
    Employee,
    Order,
    OrderDetail,
    Origin,
    PlacedOrder,
    Shipper,
)
from .amounts import AMOUNT, line_total, total

OPEN = Q(shipped_date__isnull=True)
SHIPPED_LATE = Q(shipped_date__gt=F("required_date"))


@dataclass(frozen=True)
class NewLine:
    """One product on an order that is about to be placed, at today's price unless it has its own."""

    product_id: int
    quantity: int
    discount: Decimal = Decimal(0)
    unit_price: Decimal | None = None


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
    """How many orders there are, and how many of them are open, overdue or were shipped late."""
    return Order.objects.aggregate(
        all=Count("order_id"),
        open=Count("order_id", filter=OPEN),
        overdue=Count("order_id", filter=is_overdue()),
        shipped_late=Count("order_id", filter=SHIPPED_LATE),
    )


def is_overdue() -> Q:
    """Condition for the open orders that should have been shipped before today."""
    return OPEN & Q(required_date__lt=timezone.localdate())


def get_order_lines() -> QuerySet[OrderDetail]:
    """Order lines with their order, customer and product pre-loaded."""
    return OrderDetail.objects.select_related("order__customer", "product").order_by(
        "-order__order_date", "-order_id", "product_id"
    )


@transaction.atomic
def place_order(
    *,
    customer: Customer,
    employee: Employee | None,
    shipper: Shipper,
    required_date: date,
    freight: Decimal,
    lines: Iterable[NewLine],
    origin: Origin,
    placed_by: User | None = None,
    on: date | None = None,
) -> Order:
    """Save a new order and take its products out of stock. Without a date it is for today."""
    lines = list(lines)
    order_date = on or timezone.localdate()
    products = ledger.lock_products(line.product_id for line in lines)
    order = Order.objects.create(
        order_id=_next_order_id(),
        customer=customer,
        employee=employee,
        order_date=order_date,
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
            unit_price=(
                products[line.product_id].unit_price if line.unit_price is None else line.unit_price
            ),
            quantity=line.quantity,
            discount=line.discount,
        )
        for line in lines
    )
    PlacedOrder.objects.create(order=order, placed_by=placed_by, origin=origin)
    ledger.move(
        {line.product_id: -line.quantity for line in lines},
        reason=MovementReason.SOLD,
        on=order_date,
        moved_by=placed_by,
        order=order,
    )
    return order


def _next_order_id() -> int:
    """The number after the highest one ever used. Northwind's table doesn't number orders itself."""
    if connection.vendor == "postgresql":
        # The next order waits here until this one is saved, so both get their own number
        with connection.cursor() as cursor:
            cursor.execute("LOCK TABLE orders IN SHARE ROW EXCLUSIVE MODE")
    highest = (
        model.objects.aggregate(highest=Max("order_id"))["highest"] or 0
        for model in (Order, CancelledOrder)
    )
    return max(highest) + 1


@transaction.atomic
def ship_order(order_id: int) -> None:
    """Mark an open order as shipped today."""
    order = _lock_open_order(order_id).order
    order.shipped_date = timezone.localdate()
    order.save(update_fields=["shipped_date"])


@transaction.atomic
def cancel_order(order_id: int, cancelled_by: User) -> None:
    """Remove an open order and put its products back in stock."""
    order = _lock_open_order(order_id).order
    lines = order.details.order_by("product_id")
    CancelledOrder.objects.create(
        order_id=order.pk,
        customer=order.customer,
        order_date=order.order_date,
        value=sum(line.line_total for line in lines),
        cancelled_by=cancelled_by,
    )
    ledger.move(
        {line.product_id: line.quantity for line in lines},
        reason=MovementReason.CANCELLED,
        on=timezone.localdate(),
        moved_by=cancelled_by,
        order=order,
    )
    lines.delete()
    order.delete()


def _lock_open_order(order_id: int) -> PlacedOrder:
    """The placed order, locked so that it can't be shipped and cancelled at the same time."""
    placement = PlacedOrder.objects.select_for_update().filter(pk=order_id).first()
    # The order itself is only read now that the lock is there. Joined into the query above it
    # could be the copy from before someone else's change.
    if placement is None or placement.order.shipped_date:
        raise OrderNotOpen
    return placement
