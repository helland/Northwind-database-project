"""How amounts, counts, dates and statuses look on the pages."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.utils.dateformat import format as format_date

from portal.models import QuoteStatus
from stock.models import PurchaseStatus, StockStatus

from .fields import to_cents
from .models import OrderStatus

NO_VALUE = "-"

# Bootstrap's name for the colour of each status
STATUS_COLOURS = {
    StockStatus.IN_STOCK: "success",
    StockStatus.ON_ORDER: "primary",
    StockStatus.REORDER: "warning",
    StockStatus.DISCONTINUED: "danger",
    OrderStatus.OPEN: "primary",
    OrderStatus.OVERDUE: "danger",
    OrderStatus.SHIPPED: "success",
    OrderStatus.SHIPPED_LATE: "warning",
    PurchaseStatus.OPEN: "primary",
    PurchaseStatus.OVERDUE: "danger",
    PurchaseStatus.RECEIVED: "success",
    PurchaseStatus.CANCELLED: "secondary",
    QuoteStatus.REQUESTED: "primary",
    QuoteStatus.OFFERED: "warning",
    QuoteStatus.EXPIRED: "secondary",
    QuoteStatus.ACCEPTED: "success",
    QuoteStatus.DECLINED: "secondary",
    QuoteStatus.REFUSED: "danger",
}

Status = OrderStatus | PurchaseStatus | QuoteStatus | StockStatus

Number = Decimal | float | int


def money(value: Number | None) -> str:
    return NO_VALUE if value is None else f"${to_cents(Decimal(value)):,}"


def count(value: int | None) -> str:
    return NO_VALUE if value is None else f"{value:,}"


def one_decimal(value: Number | None) -> str:
    return NO_VALUE if value is None else f"{value:,.1f}"


def percent(value: Number | None) -> str:
    return NO_VALUE if value is None else f"{value:,.1f}%"


def change(value: Number | None) -> str:
    """A percentage with its sign, for something that went up or down."""
    return NO_VALUE if value is None else f"{value:+,.1f}%"


def day(value: date | None) -> str:
    """A date with the year first, so that a table sorts it right as text."""
    return NO_VALUE if value is None else f"{value:%Y-%m-%d}"


def month(value: date | None) -> str:
    return NO_VALUE if value is None else format_date(value, "F Y")


def text(value: str | None) -> str:
    return (value or "").strip() or NO_VALUE


def status(value: Status) -> str:
    return str(value.label)
