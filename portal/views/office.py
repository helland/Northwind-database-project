"""The pages where the office gives customers access and answers their quotes."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from main.models import Customer
from main.roles import (
    ANSWER_QUOTES,
    INVITE_CUSTOMERS,
    REMOVE_CUSTOMERS,
    SEE_OFFICE,
    only_for,
)
from main.services.catalogue import get_all_shippers
from main.services.freight import estimate_freight
from main.status_filter import filter_by_status

from ..forms import OfferForm, RefuseForm
from ..models import CustomerAccess, Quote, QuoteStatus
from ..services import access, quotes
from ..services.ordering import get_latest_order


@only_for(INVITE_CUSTOMERS)
def customer_access_view(request: HttpRequest, customer_id: str) -> HttpResponse:
    """Who can see the orders of a customer, and the links that nobody used yet."""
    customer = get_object_or_404(Customer, pk=customer_id)
    if request.method == "POST":
        access.invite(customer, invited_by=request.user)
        messages.success(request, "The link is ready. Copy it and send it to the customer.")
        return redirect("customer-access", customer.pk)
    rows = list(access.get_access(customer))
    return render(request, "portal/office/customer_access.html", {
        "customer": customer,
        "accounts": [row for row in rows if row.user],
        "invitations": [(row, _link(request, row)) for row in rows if not row.user],
    })


def _link(request: HttpRequest, invitation: CustomerAccess) -> str:
    """The address to send, with the name of this site in it."""
    return request.build_absolute_uri(
        reverse("join-portal", args=[access.get_token(invitation)])
    )


@only_for(REMOVE_CUSTOMERS)
@require_POST
def remove_access_view(request: HttpRequest, customer_id: str, access_id: int) -> HttpResponse:
    row = get_object_or_404(CustomerAccess, pk=access_id, customer=customer_id)
    row.delete()
    messages.success(
        request,
        f"{row.user} can't see these orders anymore." if row.user else "The link doesn't work anymore.",
    )
    return redirect("customer-access", customer_id)


@only_for(SEE_OFFICE)
def quotes_view(request: HttpRequest) -> HttpResponse:
    """All quotes, or only those with the chosen status."""
    statuses = {
        "to_answer": ("To answer", quotes.TO_ANSWER),
        "offered": ("Offered", quotes.is_open_offer()),
        "expired": ("Expired", quotes.is_expired_offer()),
        "accepted": ("Accepted", quotes.ACCEPTED),
    }
    rows, buttons = filter_by_status(
        request, quotes.get_all_quotes(), statuses, quotes.count_quotes()
    )
    return render(request, "portal/office/quotes.html", {
        "quotes": rows,
        "status_buttons": buttons,
    })


@only_for(SEE_OFFICE)
def quote_view(request: HttpRequest, quote_id: int) -> HttpResponse:
    """One quote. Sales answers it here."""
    return _show(request, _find(quote_id))


@only_for(ANSWER_QUOTES)
@require_POST
def offer_quote_view(request: HttpRequest, quote_id: int) -> HttpResponse:
    quote = _find(quote_id)
    form = OfferForm(quote, request.POST, initial={})
    if not form.is_valid():
        return _show(request, quote, offer_form=form)
    try:
        quotes.offer(quote.pk, answered_by=request.user, **form.offer())
    except quotes.QuoteChanged:
        messages.error(request, "The customer closed this quote just now.")
    except quotes.NotForSale as error:
        names = ", ".join(product.product_name for product in error.products)
        messages.error(request, f"Not for sale anymore: {names}. The offer was not sent.")
    else:
        messages.success(request, "The customer can see the offer.")
    return redirect(quote)


@only_for(ANSWER_QUOTES)
@require_POST
def refuse_quote_view(request: HttpRequest, quote_id: int) -> HttpResponse:
    quote = _find(quote_id)
    form = RefuseForm(request.POST)
    if not form.is_valid():
        return _show(request, quote, refuse_form=form)
    try:
        quotes.refuse(quote.pk, answered_by=request.user, answer=form.cleaned_data["reason"])
    except quotes.QuoteChanged:
        messages.error(request, "The customer closed this quote just now.")
    else:
        messages.success(request, "The customer can see your answer.")
    return redirect(quote)


def _find(quote_id: int) -> Quote:
    return get_object_or_404(quotes.get_all_quotes(), pk=quote_id)


def _show(
    request: HttpRequest,
    quote: Quote,
    *,
    offer_form: OfferForm | None = None,
    refuse_form: RefuseForm | None = None,
) -> HttpResponse:
    return render(request, "portal/office/quote.html", {
        "quote": quote,
        "offer_form": offer_form or OfferForm(quote, initial=_suggest_offer(quote)),
        "refuse_form": refuse_form or RefuseForm(),
    })


def _suggest_offer(quote: Quote) -> dict[str, Any]:
    """The offer that was made before, or the usual shipper of this customer with its freight."""
    if quote.has_offer:
        offer = {"shipper": quote.shipper, "freight": quote.freight, "answer": quote.answer}
        if quote.current_status != QuoteStatus.EXPIRED:
            offer["valid_until"] = quote.valid_until
        return offer
    latest = get_latest_order(quote.customer)
    shipper = (latest and latest.ship_via) or get_all_shippers().first()
    if shipper is None:
        return {}
    return {"shipper": shipper, "freight": estimate_freight(shipper, quote.units)}
