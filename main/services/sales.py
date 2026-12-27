"""
Sales statistics.

Everything is worked out from the order lines that match a ``SalesFilter``, so something that was
never sold has no row. When a period is chosen, the same days one year earlier come along for
comparison, under names that end in ``_before``. Something that only sold the year before has a row
with zeros.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from typing import Any

from django.db.models import (
    Avg,
    Count,
    F,
    Q,
    QuerySet,
    Sum,
    TextChoices,
    Value,
)
from django.db.models.functions import Cast, Coalesce, Concat, TruncMonth

from ..fields import to_cents
from ..models import Order, OrderDetail
from .amounts import PRICE, full_line_total, line_total, total
from .orders import OPEN, SHIPPED_LATE

ONE_DAY = timedelta(days=1)

# Without orders for longer than this the shop was closed, not quiet
LONGEST_PAUSE = timedelta(days=366)

EMPLOYEE_NAME = Concat("order__employee__first_name", Value(" "), "order__employee__last_name")

Row = dict[str, Any]


class DiscountGroup(TextChoices):
    """What the discount report can be split by."""

    EMPLOYEE = "employee", "Employee"
    CUSTOMER = "customer", "Customer"
    CATEGORY = "category", "Category"
    PRODUCT = "product", "Product"


DISCOUNT_GROUP_FIELDS = {
    DiscountGroup.EMPLOYEE: (F("order__employee"), EMPLOYEE_NAME),
    DiscountGroup.CUSTOMER: (F("order__customer"), F("order__customer__company_name")),
    DiscountGroup.CATEGORY: (F("product__category"), F("product__category__category_name")),
    DiscountGroup.PRODUCT: (F("product_id"), F("product__product_name")),
}


@dataclass(frozen=True)
class Period:
    """A run of days, first and last included."""

    start: date
    end: date

    def __contains__(self, day: date) -> bool:
        return self.start <= day <= self.end

    def year_before(self) -> Period:
        return Period(_year_before(self.start), _year_before(self.end))


@dataclass(frozen=True)
class Comparison:
    """
    The periods with orders and the same days one year earlier.

    The year before is complete if orders were already coming in on its first day.
    """

    periods: tuple[Period, ...]
    before: tuple[Period, ...]
    first_order_before: date | None
    is_complete: bool


@dataclass(frozen=True)
class SalesFilter:
    """
    What the visitor narrowed a statistics page down to.

    Every request makes its own, because a filter remembers the comparison it looked up.
    """

    start: date | None = None
    end: date | None = None
    country: str = ""
    category_id: int | None = None

    @property
    def has_period(self) -> bool:
        return bool(self.start or self.end)

    @cached_property
    def comparison(self) -> Comparison | None:
        """The chosen period next to the year before, or nothing when it lies outside the orders."""
        return compare(list(Order.objects.dates("order_date", "day")), self.start, self.end)


def compare(
    order_days: list[date], start: date | None = None, end: date | None = None
) -> Comparison | None:
    """Put the days from ``start`` to ``end`` next to the same days one year earlier."""
    # A period stops where the orders stop. The sample data ends on 6 May 1998, so the year 1998 is
    # compared with 1 January to 6 May 1997 and not with a whole year. An order placed years later
    # starts a period of its own, so the empty years in between are not compared either.
    with_orders = _split_at_pauses(order_days)
    periods = tuple(
        Period(max(start or period.start, period.start), min(end or period.end, period.end))
        for period in with_orders
        if (start is None or start <= period.end) and (end is None or period.start <= end)
    )
    if not periods:
        return None
    before = tuple(period.year_before() for period in periods)
    days_before = (day for day in order_days if any(day in period for period in before))
    return Comparison(
        periods=periods,
        before=before,
        first_order_before=next(days_before, None),
        is_complete=any(before[0].start in period for period in with_orders),
    )


def _split_at_pauses(order_days: Iterable[date]) -> list[Period]:
    """The periods with orders. After too long a pause the next order starts a new one."""
    periods: list[Period] = []
    for day in order_days:
        if periods and day - periods[-1].end <= LONGEST_PAUSE:
            periods[-1] = Period(periods[-1].start, day)
        else:
            periods.append(Period(day, day))
    return periods


def _last_days(days: int, order_days: Iterable[date]) -> list[Period]:
    """The last so many days without the pauses, the latest first."""
    last_days = []
    for period in reversed(_split_at_pauses(order_days)):
        start = max(period.start, period.end - (days - 1) * ONE_DAY)
        last_days.append(Period(start, period.end))
        days -= (period.end - start).days + 1
        if not days:
            break
    return last_days


def _year_before(day: date) -> date:
    is_leap_day = (day.month, day.day) == (2, 29)
    return day.replace(year=day.year - 1, day=28 if is_leap_day else day.day)


def get_years() -> list[Period]:
    """The calendar years that have orders, oldest first."""
    return [
        Period(first_day, first_day.replace(month=12, day=31))
        for first_day in Order.objects.dates("order_date", "year")
    ]


def _matching_orders(sales_filter: SalesFilter, order: str = "") -> Q:
    """Condition for the filter's period and country. ``order`` is the path to the order."""
    condition = Q()
    if sales_filter.start:
        condition &= Q((f"{order}order_date__gte", sales_filter.start))
    if sales_filter.end:
        condition &= Q((f"{order}order_date__lte", sales_filter.end))
    if sales_filter.country:
        condition &= Q((f"{order}customer__country", sales_filter.country))
    return condition


def _matching_lines(sales_filter: SalesFilter) -> QuerySet[OrderDetail]:
    lines = OrderDetail.objects.filter(_matching_orders(sales_filter, "order__"))
    if sales_filter.category_id:
        lines = lines.filter(product__category=sales_filter.category_id)
    return lines


def _ordered_in(periods: Iterable[Period]) -> Q:
    """Condition for the lines of orders from any of the periods."""
    condition = Q()
    for period in periods:
        condition |= Q(order__order_date__range=(period.start, period.end))
    return condition


def _figures(when: Q | None = None, suffix: str = "") -> dict[str, Any]:
    return {
        f"orders{suffix}": Count("order_id", distinct=True, filter=when),
        f"units{suffix}": Coalesce(Sum("quantity", filter=when), 0),
        f"revenue{suffix}": total(line_total(), filter=when),
    }


def _lines_and_figures(
    sales_filter: SalesFilter,
) -> tuple[QuerySet[OrderDetail], dict[str, Any]]:
    """The order lines to look at and what to work out from them."""
    if not sales_filter.has_period:
        return _matching_lines(sales_filter), _figures()
    comparison = sales_filter.comparison
    if comparison is None:
        return OrderDetail.objects.none(), _figures()
    now, before = _ordered_in(comparison.periods), _ordered_in(comparison.before)
    lines = _matching_lines(replace(sales_filter, start=None, end=None)).filter(now | before)
    return lines, _figures(now) | _figures(before, "_before")


def _sales(sales_filter: SalesFilter, *fields: str, **names: Any) -> list[Row]:
    """Orders, units and revenue per combination of the given fields, best seller first."""
    lines, figures = _lines_and_figures(sales_filter)
    rows = lines.values(*fields, **names).annotate(**figures)
    return list(rows.order_by("-revenue", *fields, *names))


def _add_change(row: Row, key: str = "revenue") -> Row:
    """Add how many percent ``key`` went up or down since the year before."""
    before = row.get(f"{key}_before")
    row["change"] = (row[key] - before) / before * 100 if before else None
    return row


def totals(sales_filter: SalesFilter) -> Row:
    """Orders, units and revenue for the whole filter."""
    lines, figures = _lines_and_figures(sales_filter)
    return _add_change(lines.aggregate(**figures))


def totals_for(**conditions: Any) -> Row:
    """Orders, units and revenue of the order lines that meet the conditions, over all years."""
    return OrderDetail.objects.filter(**conditions).aggregate(**_figures())


def units_sold(days: int, *, until: date) -> dict[int, int]:
    """Units sold of each product, by id, over the last so many days of business."""
    order_days = Order.objects.filter(order_date__lte=until).dates("order_date", "day")
    lines = OrderDetail.objects.filter(_ordered_in(_last_days(days, [*order_days, until])))
    sold = lines.values("product_id").annotate(units=Sum("quantity"))
    return dict(sold.values_list("product_id", "units"))


def by_employee(sales_filter: SalesFilter) -> list[Row]:
    """Orders and revenue per employee."""
    rows = _sales(sales_filter, employee_id=F("order__employee"), employee=EMPLOYEE_NAME)
    return [_add_change(row) for row in rows]


def by_category(sales_filter: SalesFilter) -> list[Row]:
    """Units and revenue per product category."""
    rows = _sales(
        sales_filter,
        category_id=F("product__category"),
        category=F("product__category__category_name"),
    )
    return [_add_change(row) for row in rows]


def by_supplier(sales_filter: SalesFilter) -> list[Row]:
    """Units and revenue per supplier."""
    rows = _sales(
        sales_filter,
        supplier_id=F("product__supplier"),
        supplier=F("product__supplier__company_name"),
    )
    return [_add_change(row) for row in rows]


def by_product(sales_filter: SalesFilter, limit: int | None = None) -> list[Row]:
    """Units and revenue per product, only the best sellers when there is a limit."""
    rows = _sales(sales_filter, "product_id", product_name=F("product__product_name"))
    return [_add_change(row) for row in rows[:limit]]


def by_country(sales_filter: SalesFilter) -> list[Row]:
    """Orders and revenue per country the customers are in."""
    rows = _sales(sales_filter, country=F("order__customer__country"))
    return [_add_change(row) for row in rows]


def by_month(sales_filter: SalesFilter) -> list[Row]:
    """Orders and revenue per month, oldest first, each next to the same month one year earlier."""
    comparison = sales_filter.comparison
    if comparison is None:
        return []
    start, end = comparison.periods[0].start, comparison.periods[-1].end
    sold = {
        row["month"]: row
        for row in _sales(
            replace(sales_filter, start=start, end=end), month=TruncMonth("order__order_date")
        )
    }
    # Zeros are for a month in which others bought but nobody matched the filter. A month without
    # any order has no row, and the same month a year later has nothing next to it.
    nothing = {"orders": 0, "units": 0, "revenue": Decimal(0), "revenue_before": Decimal(0)}
    months_with_orders = set(Order.objects.dates("order_date", "month"))
    rows = []
    for month in Order.objects.filter(order_date__range=(start, end)).dates("order_date", "month"):
        row = nothing | sold.get(month, {}) | {"month": month}
        month_before = _year_before(month)
        row["revenue_before"] = (
            sold.get(month_before, nothing)["revenue_before"]
            if month_before in months_with_orders
            else None
        )
        rows.append(_add_change(row))
    return rows


def average_order_value(sales_filter: SalesFilter) -> list[Row]:
    """Average value of an order per customer, highest first."""
    rows = [
        row
        for row in _sales(
            sales_filter,
            customer_id=F("order__customer"),
            customer=F("order__customer__company_name"),
        )
        if row["orders"]
    ]
    for row in rows:
        row["average"] = to_cents(row["revenue"] / row["orders"])
        if row.get("orders_before"):
            row["average_before"] = to_cents(row["revenue_before"] / row["orders_before"])
        _add_change(row, "average")
    return sorted(rows, key=lambda row: row["average"], reverse=True)


def discounts(sales_filter: SalesFilter, group: DiscountGroup) -> list[Row]:
    """What discounts cost for each employee, customer, category or product, most expensive first."""
    group_id, name = DISCOUNT_GROUP_FIELDS[group]
    rows = list(
        _matching_lines(sales_filter)
        .values(group_id=group_id, name=name)
        .annotate(
            lines=Count("product_id"),
            discounted_lines=Count("product_id", filter=Q(discount__gt=0)),
            full_price=total(full_line_total()),
            revenue=total(line_total()),
        )
    )
    for row in rows:
        row["cost"] = row["full_price"] - row["revenue"]
        row["share"] = Decimal(100 * row["discounted_lines"]) / row["lines"]
        row["average_discount"] = 100 * row["cost"] / row["full_price"] if row["full_price"] else 0
    return sorted(rows, key=lambda row: row["cost"], reverse=True)


def deliveries(sales_filter: SalesFilter) -> list[Row]:
    """Delivery time, late deliveries and freight per shipping company, the fastest first."""
    rows = list(
        Order.objects.filter(_matching_orders(sales_filter))
        .values(shipper_id=F("ship_via"), shipper=F("ship_via__company_name"))
        .annotate(
            shipped=Count("order_id", filter=~OPEN),
            still_open=Count("order_id", filter=OPEN),
            late=Count("order_id", filter=SHIPPED_LATE),
            average_time=Avg(F("shipped_date") - F("order_date")),
            total_freight=total(Cast("freight", PRICE)),
            average_freight=Avg(Cast("freight", PRICE)),
        )
    )
    for row in rows:
        time = row.pop("average_time")
        row["average_days"] = None if time is None else time / ONE_DAY
        row["late_share"] = Decimal(100 * row["late"]) / row["shipped"] if row["shipped"] else None
    return sorted(rows, key=lambda row: (row["average_days"] is None, row["average_days"] or 0))
