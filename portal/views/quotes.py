"""The pages where customers ask for a quote and answer Northwind's offer."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from main.models import Customer
from stock.services.ledger import NotEnoughStock

from ..decorators import customer_only
from ..forms import AcceptForm, LineFormSet, QuestionForm
from ..models import Quote
from ..services import quotes
from .orders import product_to_start_with


@customer_only
def my_quotes_view(request: HttpRequest, customer: Customer) -> HttpResponse:
    return render(request, "portal/quotes.html", {
        "quotes": quotes.get_all_quotes().filter(customer=customer),
    })


@customer_only
def ask_for_quote_view(request: HttpRequest, customer: Customer) -> HttpResponse:
    form = QuestionForm(request.POST or None)
    line_forms = LineFormSet(request.POST or None, start_with=product_to_start_with(request))
    if request.method == "POST" and form.is_valid() and line_forms.is_valid():
        quote = quotes.ask(customer, request.user, line_forms.lines(), **form.cleaned_data)
        messages.success(request, "Northwind has your question. The answer comes on this page.")
        return redirect("my-quote", quote.pk)
    return render(request, "portal/new_quote.html", {"form": form, "line_forms": line_forms})


@customer_only
def my_quote_view(request: HttpRequest, customer: Customer, quote_id: int) -> HttpResponse:
    return _show(request, _own_quote(customer, quote_id))


@customer_only
@require_POST
def accept_quote_view(request: HttpRequest, customer: Customer, quote_id: int) -> HttpResponse:
    quote = _own_quote(customer, quote_id)
    form = AcceptForm(request.POST)
    if not form.is_valid():
        return _show(request, quote, form)
    try:
        order = quotes.accept(quote.pk, accepted_by=request.user, **form.cleaned_data)
    except quotes.QuoteChanged:
        messages.error(request, "This offer has changed or expired just now. Nothing is ordered.")
    except NotEnoughStock as shortage:
        for line in quote.lines.all():
            if line.product_id in shortage.in_stock:
                messages.error(
                    request,
                    f"Only {shortage.in_stock[line.product_id]} of {line.product} are in stock. "
                    "Nothing is ordered yet. Try again later or ask your contact.",
                )
    else:
        messages.success(request, f"Thank you. Order {order.pk} is placed.")
        return redirect("my-order", order.pk)
    return redirect("my-quote", quote.pk)


@customer_only
@require_POST
def decline_quote_view(request: HttpRequest, customer: Customer, quote_id: int) -> HttpResponse:
    quote = _own_quote(customer, quote_id)
    try:
        quotes.decline(quote.pk)
    except quotes.QuoteChanged:
        messages.error(request, "This quote was closed already.")
    else:
        messages.success(request, "Northwind can see that you don't need this quote.")
    return redirect("my-quote", quote.pk)


def _own_quote(customer: Customer, quote_id: int) -> Quote:
    return get_object_or_404(quotes.get_all_quotes(), pk=quote_id, customer=customer)


def _show(request: HttpRequest, quote: Quote, form: AcceptForm | None = None) -> HttpResponse:
    return render(request, "portal/quote.html", {
        "quote": quote,
        "form": form or AcceptForm(initial={"to_pay": quote.to_pay}),
    })
