"""
Admin configuration for Northwind models.

``OrderDetail``, ``CustomerCustomerDemo`` and ``EmployeeTerritory`` are missing on purpose. Their
tables have a primary key of two columns, which Django's admin can't handle, not even as an inline:
the page shows, but saving it fails. ``OrderAdmin`` shows the order lines as a read-only field.
"""

from __future__ import annotations

from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString

from . import formats
from .forms import AdminSignInForm
from .models import (
    CancelledOrder,
    Category,
    Customer,
    CustomerDemographic,
    Employee,
    Order,
    PlacedOrder,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    Shipper,
    Supplier,
    Territory,
    UsState,
)

admin.site.login_form = AdminSignInForm


class ReadOnly:
    """For rows that only change on the site, because other rows have to change along."""

    def has_add_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("supplier_id", "company_name", "contact_name", "city", "country", "phone")
    search_fields = ("company_name", "contact_name", "city", "country")
    list_filter = ("country",)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("category_id", "category_name", "description")
    search_fields = ("category_name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("product_id", "product_name", "supplier", "category", "unit_price", "units_in_stock", "discontinued")
    list_select_related = ("supplier", "category")
    search_fields = ("product_name",)
    list_filter = ("category", "discontinued")

    def get_readonly_fields(
        self, request: HttpRequest, obj: Product | None = None
    ) -> tuple[str, ...]:
        """Purchases, orders and stock counts change the units. A new product starts with some."""
        return ("units_in_stock", "units_on_order") if obj else ("units_on_order",)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("customer_id", "company_name", "contact_name", "city", "country")
    search_fields = ("company_name", "contact_name", "city")
    list_filter = ("country",)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "first_name", "last_name", "title", "city", "country")
    search_fields = ("first_name", "last_name", "title")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_id", "customer", "employee", "order_date", "shipped_date", "ship_via")
    list_select_related = ("customer", "employee", "ship_via")
    search_fields = ("order_id",)
    list_filter = ("ship_via",)
    readonly_fields = ("order_lines",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        """New orders are placed on the site, because the admin can't add their products."""
        return False

    @admin.display(description="Order lines")
    def order_lines(self, order: Order) -> SafeString:
        lines = order.details.select_related("product")
        rows = ((line.quantity, line.product, formats.money(line.line_total)) for line in lines)
        return format_html("<ul>{}</ul>", format_html_join("", "<li>{} x {}, {}</li>", rows))


@admin.register(PlacedOrder)
class PlacedOrderAdmin(ReadOnly, admin.ModelAdmin):
    """Shows who placed what. Orders are cancelled on the site, which puts the stock back."""

    list_display = ("order", "origin", "placed_by", "placed_at")
    list_select_related = ("order", "placed_by")
    list_filter = ("origin",)


@admin.register(CancelledOrder)
class CancelledOrderAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ("order_id", "customer", "order_date", "value", "cancelled_by", "cancelled_at")
    list_select_related = ("customer", "cancelled_by")


@admin.register(Shipper)
class ShipperAdmin(admin.ModelAdmin):
    list_display = ("shipper_id", "company_name", "phone")


@admin.register(CustomerDemographic)
class CustomerDemographicAdmin(admin.ModelAdmin):
    list_display = ("customer_type_id", "customer_desc")


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ("region_id", "region_description")


@admin.register(Territory)
class TerritoryAdmin(admin.ModelAdmin):
    list_display = ("territory_id", "territory_description", "region")


@admin.register(UsState)
class UsStateAdmin(admin.ModelAdmin):
    list_display = ("state_id", "state_name", "state_abbr", "state_region")


@admin.register(ProductList)
class ProductListAdmin(admin.ModelAdmin):
    list_display = ("product_list_id", "user", "name", "created_at")
    search_fields = ("name",)
    list_filter = ("user",)


@admin.register(ProductListEntry)
class ProductListEntryAdmin(admin.ModelAdmin):
    list_display = ("entry_id", "product_list", "product", "quantity")
    list_select_related = ("product_list__user", "product")
