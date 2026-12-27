"""The pages where customers see, place and cancel their own orders."""

from __future__ import annotations

from typing import Any

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from main import formats
from main.figures import Figure
from main.models import Customer, Product
from main.services import orders, sales
from stock.services.ledger import NotEnoughStock, TooManyUnits

from ..decorators import customer_only
from ..forms import DeliveryForm, LineFormSet
from ..services import ordering
from ..services.quotes import is_open_offer

LATEST_ORDERS = 5


@customer_only
def overview(request: HttpRequest, customer: Customer) -> HttpResponse:
    """The front page of a customer."""
    own_orders = ordering.get_orders(customer)
    bought = sales.totals_for(order__customer=customer)
    return render(request, "portal/overview.html", {
        "customer": customer,
        "contact": ordering.get_contact(customer),
        "orders": own_orders[:LATEST_ORDERS],
        "figures": [
            Figure(
                "Open orders",
                formats.count(own_orders.filter(orders.OPEN).count()),
                url=reverse("my-orders"),
            ),
            Figure(
                "Offers for you",
                formats.count(customer.quotes.filter(is_open_offer()).count()),
                url=reverse("my-quotes"),
            ),
            Figure("Orders so far", formats.count(bought["orders"])),
            Figure("Ordered for", formats.money(bought["revenue"])),
        ],
    })


@customer_only
def my_orders_view(request: HttpRequest, customer: Customer) -> HttpResponse:
    return render(request, "portal/orders.html", {
        "orders": ordering.get_orders(customer),
        "cancelled_orders": customer.cancelled_orders.all(),
    })


@customer_only
def my_order_view(request: HttpRequest, customer: Customer, order_id: int) -> HttpResponse:
    """One of the customer's orders. It prints as an invoice."""
    order = get_object_or_404(ordering.get_orders(customer), pk=order_id)
    return render(request, "portal/order.html", {
        "order": order,
        "lines": orders.get_order_lines().filter(order=order),
        "to_pay": order.value + (order.freight or 0),
        "can_cancel": ordering.can_cancel(order),
    })


@customer_only
def place_order_view(request: HttpRequest, customer: Customer) -> HttpResponse:
    """The form for an order. What it comes to is shown before the order is placed."""
    latest = ordering.get_latest_order(customer)
    form = DeliveryForm(request.POST or None, usual_shipper=latest.ship_via if latest else None)
    line_forms = LineFormSet(request.POST or None, start_with=_start_with(request, customer))
    if request.method == "POST" and form.is_valid() and line_forms.is_valid():
        try:
            draft = ordering.draft_order(lines=line_forms.lines(), **form.cleaned_data)
            if request.POST.get("agreed") == str(draft.to_pay):
                order = ordering.place_draft(draft, customer, placed_by=request.user)
                messages.success(request, f"Thank you. Order {order.pk} is placed.")
                return redirect("my-order", order.pk)
        except NotEnoughStock as shortage:
            line_forms.show_stock_errors(shortage)
        else:
            if "change" not in request.POST:
                return render(request, "portal/review_order.html", {
                    "customer": customer,
                    "form": form,
                    "line_forms": line_forms,
                    "draft": draft,
                    "has_changed": "agreed" in request.POST,
                })
    return render(request, "portal/new_order.html", {"form": form, "line_forms": line_forms})


def _start_with(request: HttpRequest, customer: Customer) -> list[dict[str, Any]]:
    """The first rows of the form: an earlier order again, or the product someone came from."""
    if request.method == "POST" or not request.GET.get("again", "").isdecimal():
        return product_to_start_with(request)
    order = get_object_or_404(ordering.get_orders(customer), pk=request.GET["again"])
    again, gone = ordering.split_lines(order)
    if gone:
        names = ", ".join(str(line.product) for line in gone)
        messages.warning(request, f"Not for sale anymore: {names}.")
    return [{"product": line.product_id, "quantity": line.quantity} for line in again]


def product_to_start_with(request: HttpRequest) -> list[dict[str, Any]]:
    """A row with the product in the address, if there is one."""
    if not request.GET.get("product", "").isdecimal():
        return []
    return [{"product": get_object_or_404(Product, pk=request.GET["product"]).pk}]


@customer_only
@require_POST
def cancel_my_order_view(request: HttpRequest, customer: Customer, order_id: int) -> HttpResponse:
    order = get_object_or_404(ordering.get_orders(customer), pk=order_id)
    try:
        ordering.cancel(order, cancelled_by=request.user)
    except (orders.OrderNotOpen, TooManyUnits):
        messages.error(request, f"Order {order_id} can't be cancelled here. Ask your contact.")
        return redirect("my-order", order_id)
    messages.success(request, f"Order {order_id} is cancelled.")
    return redirect("my-orders")
