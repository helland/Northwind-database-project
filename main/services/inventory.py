"""Stock levels, what they are worth and what to buy more of."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import F
from django.db.models.functions import Cast

from ..models import Product, StockStatus, Supplier
from .amounts import PRICE, total
from .catalogue import get_all_products

# A purchase fills the stock up to this many times the reorder level
STOCK_TARGET = 2


@dataclass(frozen=True)
class Purchase:
    """A product to buy more of, and how many units."""

    product: Product
    quantity: int


def get_stock(category_id: int | None = None) -> list[Product]:
    """Products by category and name, for one category if given."""
    products = get_all_products().order_by("category__category_name", "product_name")
    if category_id:
        products = products.filter(category=category_id)
    return list(products)


def get_stock_value() -> Decimal:
    """What all units in stock are worth."""
    value = total(Cast("unit_price", PRICE) * F("units_in_stock"))
    return Product.objects.aggregate(value=value)["value"]


def suggest_purchases(products: list[Product]) -> dict[Supplier | None, list[Purchase]]:
    """What to buy from each supplier."""
    purchases = defaultdict(list)
    for product in products:
        if product.stock_status == StockStatus.REORDER:
            available = (product.units_in_stock or 0) + (product.units_on_order or 0)
            target = STOCK_TARGET * (product.reorder_level or 0)
            quantity = max(target - available, 1)
            purchases[product.supplier].append(Purchase(product, quantity))
    return dict(purchases)
