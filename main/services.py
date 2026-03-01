"""
Service layer for Northwind data queries.

Encapsulates complex ORM queries so views stay thin.  Every public function
returns plain data (querysets, dicts, lists) — no HTTP concerns.
"""

from __future__ import annotations

from django.db.models import (
    Avg,
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Sum,
    Value,
)
from django.db.models.functions import ExtractMonth, ExtractYear, TruncMonth

from .models import (
    Category,
    Customer,
    Employee,
    Order,
    OrderDetail,
    Product,
    Shipper,
    Supplier,
)


# ---------------------------------------------------------------------------
# Basic listing helpers (with select_related for performance)
# ---------------------------------------------------------------------------


def get_all_products():
    """Products with supplier and category pre-loaded."""
    return Product.objects.select_related("supplier", "category").order_by("product_name")


def get_all_orders():
    """Orders with customer, employee, shipper pre-loaded."""
    return Order.objects.select_related("customer", "employee", "ship_via").order_by(
        "-order_date"
    )


def get_order_lines():
    """Order detail lines with related order/product/customer."""
    return (
        OrderDetail.objects.select_related(
            "order", "order__customer", "product"
        )
        .order_by("order__order_id")
    )


def get_all_suppliers():
    return Supplier.objects.order_by("company_name")


def get_all_customers():
    return Customer.objects.order_by("company_name")


def get_all_employees():
    return Employee.objects.select_related("reports_to").order_by("last_name")


def get_all_shippers():
    return Shipper.objects.order_by("company_name")


def get_all_categories():
    return Category.objects.order_by("category_name")


# ---------------------------------------------------------------------------
# Statistics / analytics queries
# ---------------------------------------------------------------------------


def employee_sales_stats():
    """
    Total revenue per employee.

    Returns a queryset of dicts:
        employee_id, first_name, last_name, total_orders, total_revenue
    """
    return (
        Employee.objects.annotate(
            total_orders=Count("orders", distinct=True),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("orders__details__unit_price")
                    * F("orders__details__quantity")
                    * (Value(1) - F("orders__details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .values(
            "employee_id",
            "first_name",
            "last_name",
            "total_orders",
            "total_revenue",
        )
        .order_by("-total_revenue")
    )


def sales_by_category():
    """
    Total revenue per product category.

    Returns a queryset of dicts:
        category_name, total_quantity, total_revenue
    """
    return (
        Category.objects.annotate(
            total_quantity=Sum("products__order_details__quantity"),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("products__order_details__unit_price")
                    * F("products__order_details__quantity")
                    * (Value(1) - F("products__order_details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .values("category_name", "total_quantity", "total_revenue")
        .order_by("-total_revenue")
    )


def vendor_revenue():
    """
    Total revenue generated per supplier / vendor.

    Returns a queryset of dicts:
        company_name, total_products_sold, total_revenue
    """
    return (
        Supplier.objects.annotate(
            total_products_sold=Sum("products__order_details__quantity"),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("products__order_details__unit_price")
                    * F("products__order_details__quantity")
                    * (Value(1) - F("products__order_details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .values("company_name", "total_products_sold", "total_revenue")
        .order_by("-total_revenue")
    )


def monthly_sales():
    """
    Revenue aggregated by month.

    Returns a queryset of dicts:
        month (date), order_count, total_revenue
    """
    return (
        Order.objects.annotate(month=TruncMonth("order_date"))
        .values("month")
        .annotate(
            order_count=Count("order_id"),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("details__unit_price")
                    * F("details__quantity")
                    * (Value(1) - F("details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .order_by("month")
    )


def avg_order_value_per_customer():
    """
    Average order value for each customer.

    Returns a queryset of dicts:
        company_name, order_count, avg_order_value
    """
    return (
        Customer.objects.annotate(
            order_count=Count("orders", distinct=True),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("orders__details__unit_price")
                    * F("orders__details__quantity")
                    * (Value(1) - F("orders__details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .annotate(
            avg_order_value=ExpressionWrapper(
                F("total_revenue") / F("order_count"),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        )
        .values("company_name", "order_count", "avg_order_value")
        .filter(order_count__gt=0)
        .order_by("-avg_order_value")
    )


def delivery_times_per_shipper():
    """
    Average delivery time (shipped_date - order_date) per shipping company.

    Returns a queryset of dicts:
        company_name, total_shipments, avg_days
    """
    return (
        Shipper.objects.annotate(
            total_shipments=Count("orders", distinct=True),
            avg_days=Avg(
                F("orders__shipped_date") - F("orders__order_date"),
            ),
        )
        .values("company_name", "total_shipments", "avg_days")
        .order_by("avg_days")
    )


def top_products(limit: int = 20):
    """
    Top-selling products by revenue.

    Returns a queryset of dicts:
        product_name, total_quantity, total_revenue
    """
    return (
        Product.objects.annotate(
            total_quantity=Sum("order_details__quantity"),
            total_revenue=Sum(
                ExpressionWrapper(
                    F("order_details__unit_price")
                    * F("order_details__quantity")
                    * (Value(1) - F("order_details__discount")),
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
            ),
        )
        .values("product_name", "total_quantity", "total_revenue")
        .order_by("-total_revenue")[:limit]
    )


def inventory_summary():
    """
    Inventory overview: stock levels, reorder status, value.

    Returns a queryset of dicts with product info + computed fields.
    """
    return (
        Product.objects.select_related("supplier", "category")
        .values(
            "product_name",
            "category__category_name",
            "supplier__company_name",
            "unit_price",
            "units_in_stock",
            "units_on_order",
            "reorder_level",
            "discontinued",
        )
        .order_by("category__category_name", "product_name")
    )
