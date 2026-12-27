"""How long the stock lasts, what it is worth and what to buy more of."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import ceil

from django.db.models import F
from django.db.models.functions import Cast
from django.utils import timezone

from main.models import Product, Supplier
from main.services.amounts import PRICE, total
from main.services.catalogue import get_all_products
from main.services.sales import units_sold

from ..models import StockStatus

# How fast a product sells is measured over this many days
SALES_DAYS = 90

# Buy more of a product that will be sold out within this many days, and then enough for this many
SHORT_BELOW_DAYS = 30
BUY_FOR_DAYS = 60

# A purchase also fills the stock up to this many times the reorder level
STOCK_TARGET = 2

# Northwind buys in whole tens
PACK_SIZE = 10


@dataclass(frozen=True)
class StockLevel:
    """A product with the units sold over the last ``SALES_DAYS`` days."""

    product: Product
    sold: int

    @property
    def in_stock(self) -> int:
        return self.product.units_in_stock or 0

    @property
    def on_order(self) -> int:
        return self.product.units_on_order or 0

    @property
    def reorder_level(self) -> int:
        return self.product.reorder_level or 0

    @property
    def days_left(self) -> int | None:
        """Days until the units in stock are sold, or nothing when the product doesn't sell."""
        return self._days(self.in_stock)

    @property
    def status(self) -> StockStatus:
        """Units that are already on their way count as stock."""
        if self.product.discontinued:
            return StockStatus.DISCONTINUED
        if self._is_too_little(self.in_stock + self.on_order):
            return StockStatus.REORDER
        if self._is_too_little(self.in_stock):
            return StockStatus.ON_ORDER
        return StockStatus.IN_STOCK

    @property
    def to_buy(self) -> int:
        """Units to buy, or 0 while there is enough."""
        if self.status != StockStatus.REORDER:
            return 0
        target = max(self.sold * BUY_FOR_DAYS / SALES_DAYS, STOCK_TARGET * self.reorder_level)
        packs = ceil((target - self.in_stock - self.on_order) / PACK_SIZE)
        return max(packs, 1) * PACK_SIZE

    def _days(self, units: int) -> int | None:
        return units * SALES_DAYS // self.sold if self.sold else None

    def _is_too_little(self, units: int) -> bool:
        days = self._days(units)
        return units <= self.reorder_level or (days is not None and days < SHORT_BELOW_DAYS)


def get_levels(
    *, category_id: int | None = None, supplier: Supplier | None = None, on: date | None = None
) -> list[StockLevel]:
    """The products by category and name, all of them or those of one category or supplier."""
    products = get_all_products().order_by("category__category_name", "product_name")
    if category_id:
        products = products.filter(category=category_id)
    if supplier:
        products = products.filter(supplier=supplier)
    return _with_sales(products, on)


def get_level(product: Product) -> StockLevel:
    """One product."""
    (level,) = _with_sales([product])
    return level


def _with_sales(products: Iterable[Product], on: date | None = None) -> list[StockLevel]:
    sold = units_sold(SALES_DAYS, until=on or timezone.localdate())
    return [StockLevel(product, sold.get(product.pk, 0)) for product in products]


def get_stock_value() -> Decimal:
    """What all units in stock are worth."""
    value = total(Cast("unit_price", PRICE) * F("units_in_stock"))
    return Product.objects.aggregate(value=value)["value"]


def suggest_purchases(levels: Iterable[StockLevel]) -> dict[Supplier | None, list[StockLevel]]:
    """What to buy more of, by supplier."""
    purchases = defaultdict(list)
    for level in levels:
        if level.to_buy:
            purchases[level.product.supplier].append(level)
    return dict(purchases)
