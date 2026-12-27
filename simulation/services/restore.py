"""Takes the database back to Northwind as it came."""

from __future__ import annotations

from collections import Counter

from django.db import transaction
from django.db.models import Sum

from main.models import CancelledOrder, Order, OrderDetail, Origin, PlacedOrder, Product
from portal.models import Quote
from stock.models import Purchase, PurchaseLine, StockMovement
from stock.services import ledger

from ..models import Simulation
from .dates import move_dates


@transaction.atomic
def restore() -> None:
    """Undo what people and the simulator did, and move the dates back to the nineties."""
    # Accounts, their access to the portal, product lists and changes made in the admin stay
    simulation = Simulation.objects.select_for_update().first()
    # Receiving goods, cancelling an order and accepting a quote lock the purchase, order or quote
    # first and the products after that. In the same order here, nobody waits for each other.
    list(Quote.objects.select_for_update())
    list(Purchase.objects.select_for_update())
    list(PlacedOrder.objects.select_for_update())
    _put_units_back()
    StockMovement.objects.all().delete()
    Purchase.objects.exclude(origin=Origin.NORTHWIND).delete()
    Purchase.objects.update(closed_on=None, is_cancelled=False)
    PurchaseLine.objects.update(received=0)

    Quote.objects.all().delete()
    placed_orders = Order.objects.exclude(placement=None)
    OrderDetail.objects.filter(order__in=placed_orders).delete()
    placed_orders.delete()
    CancelledOrder.objects.all().delete()

    if simulation:
        Order.objects.filter(shipped_date__gt=simulation.started_on).update(shipped_date=None)
        move_dates(-simulation.years_moved)
        simulation.delete()


def _put_units_back() -> None:
    products = ledger.lock_products(Product.objects.values_list("pk", flat=True))
    moved = StockMovement.objects.values_list("product_id").annotate(units=Sum("quantity"))
    for product_id, units in moved:
        products[product_id].units_in_stock -= units

    on_order = Counter()
    for line in PurchaseLine.objects.select_related("purchase"):
        on_order[line.product_id] -= line.outstanding
        if line.purchase.origin == Origin.NORTHWIND:
            on_order[line.product_id] += line.quantity
    for product_id, units in on_order.items():
        products[product_id].units_on_order += units
    Product.objects.bulk_update(products.values(), ["units_in_stock", "units_on_order"])
