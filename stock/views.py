"""Purchases, and the stock of one product. Only for the office."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from main import formats
from main.charts import Chart, next_day
from main.figures import Figure
from main.models import Origin, Product, Supplier
from main.roles import (
    CANCEL_PURCHASES,
    COUNT_STOCK,
    PLACE_PURCHASES,
    RECEIVE_GOODS,
    SEE_OFFICE,
    only_for,
)
from main.services.catalogue import get_all_products
from main.status_filter import filter_by_status

from .forms import PurchaseForm, ReceiveForm, StockCountForm
from .models import Purchase
from .services import inventory, ledger, purchases

STOCK_CHART = Chart(
    f"Units in stock over the last {inventory.SALES_DAYS} days",
    "day",
    "stock",
    "In stock",
    unit="units",
    step=next_day,
    show_name=formats.day,
)


@only_for(SEE_OFFICE)
def purchases_view(request: HttpRequest) -> HttpResponse:
    """All purchases, or only those with the chosen status."""
    statuses = {
        "open": ("On their way", purchases.OPEN),
        "overdue": ("Overdue", purchases.is_overdue()),
    }
    rows, buttons = filter_by_status(
        request, purchases.get_all_purchases(), statuses, purchases.count_purchases()
    )
    return render(request, "stock/purchases.html", {"purchases": rows, "status_buttons": buttons})


@only_for(SEE_OFFICE)
def what_to_buy_view(request: HttpRequest) -> HttpResponse:
    """Everything that is running low, by supplier."""
    return render(request, "stock/what_to_buy.html", {
        "purchases": inventory.suggest_purchases(inventory.get_levels()),
    })


@only_for(PLACE_PURCHASES)
def new_purchase_view(request: HttpRequest, supplier_id: int) -> HttpResponse:
    """The form for a purchase from one supplier."""
    supplier = get_object_or_404(Supplier, pk=supplier_id)
    levels = inventory.get_levels(supplier=supplier)
    form = PurchaseForm(
        [level for level in levels if not level.product.discontinued], request.POST or None
    )
    if request.method == "POST" and form.levels and form.is_valid():
        purchase = purchases.place_purchase(
            supplier=supplier,
            quantities=form.units(),
            expected_on=form.cleaned_data["expected_on"],
            origin=Origin.STAFF,
            placed_by=request.user,
        )
        messages.success(request, f"Purchase {purchase.pk} is placed.")
        return redirect(purchase)
    return render(request, "stock/new_purchase.html", {"supplier": supplier, "form": form})


@only_for(SEE_OFFICE)
def purchase_view(request: HttpRequest, purchase_id: int) -> HttpResponse:
    """One purchase. It prints as a letter to the supplier."""
    purchase = get_object_or_404(purchases.get_all_purchases(), pk=purchase_id)
    return _show_purchase(request, purchase, ReceiveForm(purchases.get_lines(purchase)))


@only_for(RECEIVE_GOODS)
@require_POST
def receive_goods_view(request: HttpRequest, purchase_id: int) -> HttpResponse:
    purchase = get_object_or_404(purchases.get_all_purchases(), pk=purchase_id)
    form = ReceiveForm(purchases.get_lines(purchase), request.POST)
    if not form.is_valid():
        return _show_purchase(request, purchase, form)
    units = form.units()
    try:
        purchases.receive_goods(purchase.pk, units, received_by=request.user)
    except (purchases.PurchaseNotOpen, purchases.MoreThanOrdered):
        messages.error(request, "Someone else changed this purchase just now. Nothing was received.")
    except ledger.TooManyUnits:
        messages.error(request, f"The stock of a product can't go over {ledger.MAX_UNITS:,} units.")
    else:
        messages.success(request, f"{sum(units.values()):,} units are in stock.")
    return redirect(purchase)


@only_for(CANCEL_PURCHASES)
@require_POST
def cancel_purchase_view(request: HttpRequest, purchase_id: int) -> HttpResponse:
    try:
        purchases.cancel_purchase(purchase_id)
    except purchases.PurchaseNotOpen:
        messages.error(request, f"Purchase {purchase_id} can't be cancelled.")
    else:
        messages.success(request, f"Purchase {purchase_id} is cancelled.")
    return redirect("purchase", purchase_id=purchase_id)


def _show_purchase(request: HttpRequest, purchase: Purchase, form: ReceiveForm) -> HttpResponse:
    return render(request, "stock/purchase.html", {"purchase": purchase, "form": form})


@only_for(SEE_OFFICE)
def stock_history_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """Every change in the stock of one product."""
    product = get_object_or_404(get_all_products(), pk=product_id)
    return _show_history(request, product, StockCountForm())


@only_for(COUNT_STOCK)
@require_POST
def count_stock_view(request: HttpRequest, product_id: int) -> HttpResponse:
    product = get_object_or_404(get_all_products(), pk=product_id)
    form = StockCountForm(request.POST)
    if not form.is_valid():
        return _show_history(request, product, form)
    difference = ledger.count_stock(
        product.pk,
        form.cleaned_data["units"],
        counted_by=request.user,
        note=form.cleaned_data["note"],
    )
    messages.success(
        request,
        f"The stock is changed by {difference:+,} units." if difference else "The stock was right.",
    )
    return redirect("stock-history", product_id=product.pk)


def _show_history(request: HttpRequest, product: Product, form: StockCountForm) -> HttpResponse:
    level = inventory.get_level(product)
    return render(request, "stock/history.html", {
        "product": product,
        "level": level,
        "figures": [
            Figure("In stock", formats.count(level.in_stock)),
            Figure("On order", formats.count(level.on_order)),
            Figure(f"Sold in {inventory.SALES_DAYS} days", formats.count(level.sold)),
            Figure("Days left", formats.count(level.days_left)),
        ],
        "chart": STOCK_CHART.draw(ledger.get_daily_stock(product, inventory.SALES_DAYS)),
        "incoming": purchases.get_incoming(product),
        "history": ledger.get_history(product),
        "form": form,
    })
