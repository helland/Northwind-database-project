"""Moves Northwind's own dates between the nineties and now."""

from __future__ import annotations

import re
from datetime import timedelta

from django.db.models import Exists, OuterRef, QuerySet

from main.models import Employee, Order, OrderDetail, Origin
from stock.models import Purchase

# After 28 years every date is on the same day of the week again, and leap years stay leap years
CYCLE_YEARS = 28
CYCLE = timedelta(weeks=1_461)

YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def get_northwind_orders() -> QuerySet[Order]:
    """The orders Northwind came with. One without products was typed into the admin later."""
    products = OrderDetail.objects.filter(order=OuterRef("pk"))
    return Order.objects.filter(Exists(products), placement=None)


def move_dates(years: int) -> None:
    """Move the orders, purchases and employees. ``years`` is a multiple of 28, or negative."""
    time = years // CYCLE_YEARS * CYCLE
    own_purchases = Purchase.objects.filter(origin=Origin.NORTHWIND)
    _move(get_northwind_orders(), time, "order_date", "required_date", "shipped_date")
    _move(own_purchases, time, "ordered_on", "expected_on")
    _move(Employee.objects.all(), time, "birth_date", "hire_date")

    # The notes tell in which year someone graduated or was promoted
    employees = list(Employee.objects.exclude(notes=None))
    for employee in employees:
        employee.notes = YEAR.sub(lambda year: str(int(year[0]) + years), employee.notes)
    Employee.objects.bulk_update(employees, ["notes"])


def _move(rows: QuerySet, time: timedelta, *fields: str) -> None:
    changed = list(rows)
    for row in changed:
        for field in fields:
            day = getattr(row, field)
            if day:
                setattr(row, field, day + time)
    rows.model.objects.bulk_update(changed, fields)
