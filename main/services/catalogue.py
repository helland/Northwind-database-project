"""What Northwind sells and who it buys and ships from."""

from __future__ import annotations

from django.db.models import QuerySet

from ..models import Category, Product, Shipper, Supplier


def get_all_products() -> QuerySet[Product]:
    """Products with supplier and category pre-loaded."""
    return Product.objects.select_related("supplier", "category").order_by("product_name")


def get_all_suppliers() -> QuerySet[Supplier]:
    return Supplier.objects.order_by("company_name")


def get_all_categories() -> QuerySet[Category]:
    return Category.objects.order_by("category_name")


def get_all_shippers() -> QuerySet[Shipper]:
    return Shipper.objects.order_by("company_name")
