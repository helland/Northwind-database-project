"""What the shippers charge, going by the orders they delivered."""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Cast

from ..fields import to_cents
from ..models import Order, OrderDetail, Shipper
from .amounts import PRICE, total


def get_freight_rates() -> dict[int, Decimal]:
    """The average freight per unit, by shipper id. A new shipper gets the average of the others."""
    with_freight = Order.objects.exclude(freight=None).order_by()
    freight = dict(
        with_freight.values_list("ship_via").annotate(freight=total(Cast("freight", PRICE)))
    )
    lines = OrderDetail.objects.filter(order__in=with_freight).order_by()
    units = dict(lines.values_list("order__ship_via").annotate(units=Sum("quantity")))
    average = sum(freight.values()) / sum(units.values()) if units else Decimal(0)
    return {
        shipper_id: freight[shipper_id] / units[shipper_id] if units.get(shipper_id) else average
        for shipper_id in Shipper.objects.values_list("pk", flat=True)
    }


def estimate_freight(shipper: Shipper, units: int) -> Decimal:
    """What this shipper usually charges for so many units."""
    return to_cents(get_freight_rates()[shipper.pk] * units)
