"""Orders: the list, one order as an invoice, and placing, shipping and cancelling orders."""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from stock.services.ledger import NotEnoughStock, TooManyUnits

from ..forms import OrderForm, OrderLineFormSet
from ..models import Origin, Shipper
from ..roles import CANCEL_ORDERS, PLACE_ORDERS, SEE_OFFICE, SHIP_ORDERS, only_for
from ..services import orders
from ..status_filter import filter_by_status


@only_for(SEE_OFFICE)
def orders_view(request: HttpRequest) -> HttpResponse:
    """All orders, or only those the chosen filter and shipper leave."""
    statuses = {
        "open": ("Open", orders.OPEN),
        "overdue": ("Overdue", orders.is_overdue()),
        "shipped_late": ("Shipped late", orders.SHIPPED_LATE),
    }
    order_list, buttons = filter_by_status(
        request, orders.get_all_orders(), statuses, orders.count_orders()
    )
    shipper = None
    if request.GET.get("shipper", "").isdecimal():
        shipper = get_object_or_404(Shipper, pk=request.GET["shipper"])
        order_list = order_list.filter(ship_via=shipper)
    return render(request, "main/orders_view.html", {
        "orders": order_list,
        "shipper": shipper,
        "status_buttons": buttons,
    })


@only_for(SEE_OFFICE)
def order_view(request: HttpRequest, order_id: int) -> HttpResponse:
    """One order. It prints as an invoice."""
    order = get_object_or_404(
        orders.get_all_orders().select_related("placement__placed_by"), pk=order_id
    )
    placement = getattr(order, "placement", None)
    return render(request, "main/order_view.html", {
        "order": order,
        "lines": orders.get_order_lines().filter(order=order),
        "to_pay": order.value + (order.freight or 0),
        "placement": placement,
        "can_change": placement is not None and order.shipped_date is None,
    })


@only_for(PLACE_ORDERS)
def new_order_view(request: HttpRequest) -> HttpResponse:
    """The form for a new order."""
    form = OrderForm(request.POST or None)
    line_forms = OrderLineFormSet(request.POST or None)
    if request.method == "POST" and form.is_valid() and line_forms.is_valid():
        try:
            order = orders.place_order(
                origin=Origin.STAFF,
                placed_by=request.user,
                lines=line_forms.lines(),
                **form.cleaned_data,
            )
        except NotEnoughStock as shortage:
            line_forms.show_stock_errors(shortage)
        else:
            messages.success(request, f"Order {order.pk} is placed.")
            return redirect(order)
    return render(request, "main/new_order.html", {"form": form, "line_forms": line_forms})


@only_for(SHIP_ORDERS)
@require_POST
def ship_order_view(request: HttpRequest, order_id: int) -> HttpResponse:
    try:
        orders.ship_order(order_id)
    except orders.OrderNotOpen:
        messages.error(request, f"Order {order_id} can't be shipped.")
    else:
        messages.success(request, f"Order {order_id} is shipped.")
    return redirect("order", order_id=order_id)


@only_for(CANCEL_ORDERS)
@require_POST
def cancel_order_view(request: HttpRequest, order_id: int) -> HttpResponse:
    try:
        orders.cancel_order(order_id, cancelled_by=request.user)
    except (orders.OrderNotOpen, TooManyUnits):
        messages.error(request, f"Order {order_id} can't be cancelled.")
    else:
        messages.success(
            request, f"Order {order_id} is cancelled and its products are back in stock."
        )
    return redirect("orders")
