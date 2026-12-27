"""Rows for the tests of the customer portal."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import User
from django.utils import timezone

from main.models import Customer, Product, Shipper
from main.services.orders import NewLine
from main.tests.factories import create_user

from ..models import CustomerAccess, Quote
from ..services import quotes


def create_buyer(customer: Customer, username: str = "buyer") -> User:
    """An account that sees the orders of this customer."""
    buyer = create_user(username, roles=())
    CustomerAccess.objects.create(customer=customer, user=buyer)
    return buyer


def create_quote(customer: Customer, units: dict[Product, int], *, message: str = "") -> Quote:
    """A question that Northwind hasn't answered."""
    lines = [NewLine(product.pk, quantity) for product, quantity in units.items()]
    return quotes.ask(customer, customer.access.first().user, lines, message)


def make_offer(quote: Quote, answered_by: User, **values: Any) -> None:
    """An offer without discount that is good for another two weeks, unless the values differ."""
    defaults = {
        "discounts": dict.fromkeys(quote.lines.values_list("product", flat=True), Decimal(0)),
        "shipper": Shipper.objects.first(),
        "freight": Decimal("12.50"),
        "valid_until": timezone.localdate() + timedelta(days=14),
        "answer": "",
    }
    quotes.offer(quote.pk, answered_by=answered_by, **defaults | values)
    quote.refresh_from_db()
