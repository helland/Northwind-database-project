"""Rows for the tests of purchases and stock."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.utils import timezone

from main.models import Origin, Product

from ..models import Purchase
from ..services import purchases


def create_purchase(units: dict[Product, int], **values: Any) -> Purchase:
    """A purchase from the supplier of the first product, on its way for another week."""
    defaults = {
        "supplier": next(iter(units)).supplier,
        "expected_on": timezone.localdate() + timedelta(days=7),
        "origin": Origin.STAFF,
    }
    quantities = {product.pk: quantity for product, quantity in units.items()}
    return purchases.place_purchase(quantities=quantities, **defaults | values)
