"""Orders that customers place themselves. They see what it comes to before they order."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db.models import QuerySet

from main.models import Customer, Employee, Order, OrderDetail, Origin, Product, Shipper
from main.services import orders
from main.services.catalogue import get_products_for_sale
from main.services.freight import estimate_freight
from main.services.orders import NewLine
from stock.services.ledger import NotEnoughStock


@dataclass(frozen=True)
class Draft:
    """An order at today's prices that is not placed yet."""

    shipper: Shipper
    required_date: date
    lines: list[OrderDetail]
    freight: Decimal

    @property
    def value(self) -> Decimal:
        return sum(line.line_total for line in self.lines)

    @property
    def to_pay(self) -> Decimal:
        return self.value + self.freight


def draft_order(shipper: Shipper, required_date: date, lines: Iterable[NewLine]) -> Draft:
    """Work out what an order comes to. Raises ``NotEnoughStock`` like placing it would."""
    quantities = {line.product_id: line.quantity for line in lines}
    products = Product.objects.in_bulk(quantities)
    too_few = {
        product_id: products[product_id].units_in_stock or 0
        for product_id, quantity in quantities.items()
        if quantity > (products[product_id].units_in_stock or 0)
    }
    if too_few:
        raise NotEnoughStock(too_few)
    return Draft(
        shipper=shipper,
        required_date=required_date,
        lines=[
            OrderDetail(
                product=products[product_id],
                unit_price=products[product_id].unit_price,
                quantity=quantity,
            )
            for product_id, quantity in quantities.items()
        ],
        freight=estimate_freight(shipper, sum(quantities.values())),
    )


def place_draft(draft: Draft, customer: Customer, placed_by: User) -> Order:
    """Place the order at the prices the customer saw."""
    return orders.place_order(
        customer=customer,
        employee=get_contact(customer),
        shipper=draft.shipper,
        required_date=draft.required_date,
        freight=draft.freight,
        lines=[
            NewLine(line.product_id, line.quantity, unit_price=line.unit_price)
            for line in draft.lines
        ],
        origin=Origin.PORTAL,
        placed_by=placed_by,
    )


def get_orders(customer: Customer) -> QuerySet[Order]:
    """The customer's own orders with their value, newest first."""
    return orders.get_all_orders().filter(customer=customer).select_related("placement")


def can_cancel(order: Order) -> bool:
    """Customers can take back what they ordered in the portal, until it is shipped."""
    placement = getattr(order, "placement", None)
    is_from_portal = placement is not None and placement.origin == Origin.PORTAL
    return is_from_portal and order.shipped_date is None


def cancel(order: Order, cancelled_by: User) -> None:
    """Take back an order. Raises ``OrderNotOpen`` when that is not possible."""
    if not can_cancel(order):
        raise orders.OrderNotOpen
    orders.cancel_order(order.pk, cancelled_by)


def get_latest_order(customer: Customer) -> Order | None:
    """The order whose employee and shipper are the usual ones of this customer."""
    return customer.orders.select_related("employee", "ship_via").order_by("-order_id").first()


def get_contact(customer: Customer) -> Employee | None:
    """The employee who takes the customer's orders."""
    latest = get_latest_order(customer)
    return latest.employee if latest else None


def split_lines(order: Order) -> tuple[list[OrderDetail], list[OrderDetail]]:
    """The lines of an order that can be ordered again, and those that are not for sale anymore."""
    for_sale = set(get_products_for_sale().values_list("pk", flat=True))
    lines = list(order.details.select_related("product").order_by("product_id"))
    return (
        [line for line in lines if line.product_id in for_sale],
        [line for line in lines if line.product_id not in for_sale],
    )
