"""
Simulates Northwind's business day by day, up to today.

Every weekday goods come in, orders are shipped and customers order something they ordered before.
On Mondays Northwind buys what is running low. The simulator leaves the orders and purchases of
people alone, and it doesn't order for a customer who has an account in the portal.

The random numbers of a day come from its date, so the same day always goes the same way.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from random import Random

from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils import timezone

from main.fields import to_cents
from main.models import Order, Origin, PlacedOrder, Product
from main.services import orders
from main.services.catalogue import get_products_for_sale
from main.services.orders import NewLine
from portal.services.access import get_customers_with_account
from stock.models import Purchase
from stock.services import inventory, ledger, purchases

from ..models import Simulation
from .dates import CYCLE, CYCLE_YEARS, get_northwind_orders, move_dates

logger = logging.getLogger(__name__)

MONDAY = 0
SATURDAY = 5
ONE_DAY = timedelta(days=1)

# How many days after the expected date a purchase comes in
DELAYS = (0, 0, 0, 0, 0, 0, 1, 2, 4)

OWN_PURCHASES = Q(origin__in=[Origin.NORTHWIND, Origin.SIMULATOR])


class NoOrders(Exception):
    """Without any orders of Northwind there is nothing to go by."""


@dataclass(frozen=True)
class History:
    """
    What Northwind's own orders say about a normal day.

    ``to_repeat`` has the orders that the simulator may place again. ``orders_per_day`` has the
    weekdays of the last ``SALES_DAYS`` days, when Northwind sold the most. ``usual_sales`` has the
    units per product id that so many days bring on average.
    """

    to_repeat: list[Order]
    orders_per_day: list[int]
    days_to_ship: list[int]
    usual_sales: dict[int, int]


@transaction.atomic
def start() -> Simulation:
    """Move Northwind's dates as close to today as steps of 28 years bring them."""
    last_day = _complete_orders().aggregate(day=Max("order_date"))["day"]
    if last_day is None:
        raise NoOrders
    cycles = (timezone.localdate() - last_day) // CYCLE
    started_on = last_day + cycles * CYCLE
    simulation = Simulation.objects.create(
        years_moved=cycles * CYCLE_YEARS, started_on=started_on, simulated_until=started_on
    )
    move_dates(simulation.years_moved)
    return simulation


def catch_up() -> int:
    """Simulate every day that is missing until today, and return how many there were."""
    simulation = Simulation.objects.first()
    if simulation is None or not simulation.is_behind:
        return 0
    history = _read_history(simulation.started_on)
    days = 0
    while _simulate_next_day(history):
        days += 1
    return days


def _complete_orders() -> QuerySet[Order]:
    """Northwind's own orders, without those that an administrator took something out of."""
    return get_northwind_orders().filter(
        order_date__isnull=False,
        required_date__isnull=False,
        customer__isnull=False,
        employee__isnull=False,
        ship_via__isnull=False,
        freight__isnull=False,
    )


def _read_history(last_day: date) -> History:
    people = _complete_orders().select_related("customer", "employee", "ship_via")
    own_orders = list(people.prefetch_related("details").order_by("order_id"))
    orders_on = Counter(order.order_date for order in own_orders)
    units = Counter()
    for order in own_orders:
        for line in order.details.all():
            units[line.product_id] += line.quantity
    last_days = [last_day - days_ago * ONE_DAY for days_ago in range(inventory.SALES_DAYS)]
    share = sum(orders_on[day] for day in last_days) / len(own_orders)
    with_account = get_customers_with_account()
    return History(
        to_repeat=[order for order in own_orders if order.customer_id not in with_account],
        orders_per_day=[orders_on[day] for day in last_days if day.weekday() < SATURDAY],
        days_to_ship=[
            (order.shipped_date - order.order_date).days
            for order in own_orders
            if order.shipped_date and order.shipped_date <= last_day
        ],
        usual_sales={product_id: round(share * sold) for product_id, sold in units.items()},
    )


@transaction.atomic
def _simulate_next_day(history: History) -> bool:
    """Simulate the first day that is missing. Returns whether there was one."""
    # Every process of the server runs the simulator. This lock makes them take turns.
    simulation = Simulation.objects.select_for_update().first()
    if simulation is None or not simulation.is_behind:
        return False
    day = simulation.simulated_until + ONE_DAY
    if day.weekday() < SATURDAY:
        # With all products locked first, nobody can wait for the simulator while it waits for them
        ledger.lock_products(Product.objects.values_list("pk", flat=True))
        _receive_goods(day)
        if day.weekday() == MONDAY:
            _buy_what_runs_low(day, history)
        _ship_orders(day, history, simulation.started_on)
        _place_orders(day, history)
    simulation.simulated_until = day
    simulation.save(update_fields=["simulated_until"])
    return True


def _receive_goods(day: date) -> None:
    due = Purchase.objects.filter(purchases.OPEN, OWN_PURCHASES, expected_on__lte=day)
    for purchase in due.select_for_update(skip_locked=True).order_by("pk"):
        random = Random(f"{purchase.supplier_id} {purchase.ordered_on}")
        if purchase.expected_on + random.choice(DELAYS) * ONE_DAY <= day:
            units = {line.product_id: line.outstanding for line in purchases.get_lines(purchase)}
            try:
                purchases.receive_goods(purchase.pk, units, on=day)
            except ledger.TooManyUnits:
                # It stays open, so the next day tries again
                logger.warning("No room for purchase id=%s on %s", purchase.pk, day)


def _buy_what_runs_low(day: date, history: History) -> None:
    # A product that was sold out hardly sold. Going by that alone, Northwind would buy too little
    # of it, sell out again and shrink month after month.
    levels = [
        replace(level, sold=max(level.sold, history.usual_sales.get(level.product.pk, 0)))
        for level in inventory.get_levels(on=day)
    ]
    for supplier, short in inventory.suggest_purchases(levels).items():
        if supplier:
            purchases.place_purchase(
                supplier=supplier,
                quantities={level.product.pk: level.to_buy for level in short},
                expected_on=day + purchases.USUAL_DELIVERY_TIME,
                origin=Origin.SIMULATOR,
                on=day,
            )


def _ship_orders(day: date, history: History, started_on: date) -> None:
    waiting = Order.objects.filter(orders.OPEN, order_date__isnull=False)
    # An order that someone is shipping or cancelling right now is skipped
    simulated = PlacedOrder.objects.select_for_update(skip_locked=True).filter(
        origin=Origin.SIMULATOR, order__in=waiting
    )
    own = Q(placement=None) | Q(pk__in=[placement.pk for placement in simulated])
    ready = [
        order.pk
        for order in waiting.filter(own)
        if _shipping_day(order, history, started_on) <= day
    ]
    waiting.filter(pk__in=ready).update(shipped_date=day)


def _shipping_day(order: Order, history: History, started_on: date) -> date:
    """The day an order is ready. It takes as long as one of Northwind's own orders did."""
    ready_on = (order.order_date + days * ONE_DAY for days in history.days_to_ship)
    possible = [day for day in ready_on if day > started_on]
    return Random(order.pk).choice(possible) if possible else started_on


def _place_orders(day: date, history: History) -> None:
    if not history.to_repeat:
        return
    random = Random(day.isoformat())
    for _ in range(random.choice(history.orders_per_day)):
        _repeat_order(random.choice(history.to_repeat), day)


def _repeat_order(example: Order, day: date) -> None:
    """Order the same products again, as far as they are for sale and in stock."""
    for_sale = set(get_products_for_sale().values_list("pk", flat=True))
    # While the simulator waited, people may have received or sold units on a later day
    spare_units = ledger.get_spare_units(on=day)
    example_lines = example.details.all()
    lines = [
        NewLine(
            product_id=line.product_id,
            quantity=min(line.quantity, spare_units[line.product_id]),
            discount=Decimal(str(line.discount)),
        )
        for line in example_lines
        if line.product_id in for_sale and spare_units[line.product_id] > 0
    ]
    if not lines:
        return
    units = sum(line.quantity for line in lines)
    freight_per_unit = example.freight / sum(line.quantity for line in example_lines)
    orders.place_order(
        customer=example.customer,
        employee=example.employee,
        shipper=example.ship_via,
        required_date=day + (example.required_date - example.order_date),
        freight=to_cents(freight_per_unit * units),
        lines=lines,
        origin=Origin.SIMULATOR,
        on=day,
    )
