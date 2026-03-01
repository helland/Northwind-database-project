"""Admin configuration for Northwind models."""

from django.contrib import admin

from .models import (
    Category,
    Customer,
    CustomerCustomerDemo,
    CustomerDemographic,
    Employee,
    EmployeeTerritory,
    Order,
    OrderDetail,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    Shipper,
    Supplier,
    Territory,
    UsState,
)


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
    search_fields = ("product_name",)
    list_filter = ("category", "discontinued")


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
    search_fields = ("order_id",)
    list_filter = ("ship_via",)


@admin.register(OrderDetail)
class OrderDetailAdmin(admin.ModelAdmin):
    list_display = ("order", "product", "unit_price", "quantity", "discount")


@admin.register(Shipper)
class ShipperAdmin(admin.ModelAdmin):
    list_display = ("shipper_id", "company_name", "phone")


@admin.register(CustomerDemographic)
class CustomerDemographicAdmin(admin.ModelAdmin):
    list_display = ("customer_type_id", "customer_desc")


@admin.register(CustomerCustomerDemo)
class CustomerCustomerDemoAdmin(admin.ModelAdmin):
    list_display = ("customer", "customer_type")


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ("region_id", "region_description")


@admin.register(Territory)
class TerritoryAdmin(admin.ModelAdmin):
    list_display = ("territory_id", "territory_description", "region")


@admin.register(EmployeeTerritory)
class EmployeeTerritoryAdmin(admin.ModelAdmin):
    list_display = ("employee", "territory")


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
    list_display = ("entry_id", "product_list", "product")
