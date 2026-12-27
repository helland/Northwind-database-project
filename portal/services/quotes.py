"""
Quotes: a customer asks for a price, the office makes an offer and the customer decides.

Until the customer has decided, the office can change its answer. An accepted offer becomes an
order at the offered prices.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Prefetch, Q, QuerySet
from django.utils import timezone

from main.models import Customer, Order, Origin, Product, Shipper
from main.services import orders
from main.services.catalogue import get_products_for_sale
from main.services.orders import NewLine

from ..models import Quote, QuoteLine, QuoteStatus
from .ordering import get_contact

TO_ANSWER = Q(status=QuoteStatus.REQUESTED)
ACCEPTED = Q(status=QuoteStatus.ACCEPTED)


def is_open_offer() -> Q:
    """Condition for the offers that the customer can still accept."""
    return Q(status=QuoteStatus.OFFERED, valid_until__gte=timezone.localdate())


def is_expired_offer() -> Q:
    """Condition for the offers that the customer didn't answer in time."""
    return Q(status=QuoteStatus.OFFERED, valid_until__lt=timezone.localdate())


class QuoteChanged(Exception):
    """Someone else changed the quote in the meantime, or the offer has expired."""


class NotForSale(Exception):
    """Northwind stopped selling some ``products`` of the quote."""

    def __init__(self, products: list[Product]) -> None:
        super().__init__(f"Not for sale: {products}")
        self.products = products


def get_all_quotes() -> QuerySet[Quote]:
    """Quotes with their customer and products pre-loaded, newest first."""
    lines = QuoteLine.objects.select_related("product").order_by("pk")
    return (
        Quote.objects.select_related("customer", "shipper", "requested_by", "answered_by")
        .prefetch_related(Prefetch("lines", lines))
        .order_by("-pk")
    )


def count_quotes() -> dict[str, int]:
    """How many quotes there are, and how many of them have each status that the office can pick."""
    return Quote.objects.aggregate(
        all=Count("pk"),
        to_answer=Count("pk", filter=TO_ANSWER),
        offered=Count("pk", filter=is_open_offer()),
        expired=Count("pk", filter=is_expired_offer()),
        accepted=Count("pk", filter=ACCEPTED),
    )


@transaction.atomic
def ask(customer: Customer, asked_by: User, lines: Iterable[NewLine], message: str) -> Quote:
    """Ask Northwind for a price."""
    quote = Quote.objects.create(customer=customer, requested_by=asked_by, message=message)
    QuoteLine.objects.bulk_create(
        QuoteLine(quote=quote, product_id=line.product_id, quantity=line.quantity)
        for line in lines
    )
    return quote


@transaction.atomic
def offer(
    quote_id: int,
    *,
    answered_by: User,
    discounts: Mapping[int, Decimal],
    shipper: Shipper,
    freight: Decimal,
    valid_until: date,
    answer: str,
) -> None:
    """Offer the products at today's prices. ``discounts`` goes by product id."""
    quote = _lock_undecided(quote_id)
    lines = list(quote.lines.select_related("product").order_by("pk"))
    for_sale = set(get_products_for_sale().values_list("pk", flat=True))
    not_for_sale = [line.product for line in lines if line.product_id not in for_sale]
    if not_for_sale:
        raise NotForSale(not_for_sale)
    for line in lines:
        line.offered_price = line.product.unit_price
        line.discount = discounts[line.product_id]
    QuoteLine.objects.bulk_update(lines, ["offered_price", "discount"])
    quote.shipper = shipper
    quote.freight = freight
    quote.valid_until = valid_until
    _answer(quote, QuoteStatus.OFFERED, answered_by, answer)


@transaction.atomic
def refuse(quote_id: int, *, answered_by: User, answer: str) -> None:
    """Tell the customer that there will be no offer."""
    _answer(_lock_undecided(quote_id), QuoteStatus.REFUSED, answered_by, answer)


def _answer(quote: Quote, status: QuoteStatus, answered_by: User, answer: str) -> None:
    quote.status = status
    quote.answered_by = answered_by
    quote.answer = answer
    quote.save()


@transaction.atomic
def accept(quote_id: int, *, accepted_by: User, to_pay: Decimal, required_date: date) -> Order:
    """Turn an offer into an order. ``to_pay`` is the amount that the customer agreed to."""
    quote = _lock_undecided(quote_id)
    if quote.current_status != QuoteStatus.OFFERED or quote.to_pay != to_pay:
        raise QuoteChanged
    # The offer holds until its last day, also for a product that isn't for sale anymore
    order = orders.place_order(
        customer=quote.customer,
        employee=get_contact(quote.customer),
        shipper=quote.shipper,
        required_date=required_date,
        freight=quote.freight,
        lines=[
            NewLine(line.product_id, line.quantity, line.discount, line.offered_price)
            for line in quote.lines.all()
        ],
        origin=Origin.PORTAL,
        placed_by=accepted_by,
    )
    quote.status = QuoteStatus.ACCEPTED
    quote.order = order
    quote.save(update_fields=["status", "order"])
    return order


@transaction.atomic
def decline(quote_id: int) -> None:
    """The customer doesn't want the offer, or takes the question back."""
    quote = _lock_undecided(quote_id)
    quote.status = QuoteStatus.DECLINED
    quote.save(update_fields=["status"])


def _lock_undecided(quote_id: int) -> Quote:
    """The quote, locked so that it can't be changed and accepted at the same time."""
    quote = Quote.objects.select_for_update().get(pk=quote_id)
    if quote.is_decided:
        raise QuoteChanged
    return quote
