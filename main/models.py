"""
Models for the Northwind database.

All Northwind tables use ``managed = False`` since they map to a pre-existing
PostgreSQL database.  Only ``ProductList``, ``ProductListEntry``,
``PlacedOrder`` and ``CancelledOrder`` are managed by Django (user-created data).
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .fields import PriceField, to_cents

WEB_ADDRESS_STARTS = ("http://", "https://")


class OrderStatus(models.TextChoices):
    """How far an order has come."""

    OPEN = "open", "Open"
    OVERDUE = "overdue", "Overdue"
    SHIPPED = "shipped", "Shipped"
    SHIPPED_LATE = "shipped-late", "Shipped late"


class Origin(models.TextChoices):
    """Where an order or a purchase comes from."""

    NORTHWIND = "northwind", "Northwind"
    STAFF = "staff", "Staff"
    PORTAL = "portal", "Customer portal"
    SIMULATOR = "simulator", "Simulator"


# ---------------------------------------------------------------------------
# Northwind core tables (managed = False)
# ---------------------------------------------------------------------------


class Supplier(models.Model):
    """Company that supplies products."""

    supplier_id = models.SmallIntegerField(primary_key=True)
    company_name = models.CharField(max_length=40)
    contact_name = models.CharField(max_length=30, null=True, blank=True)
    contact_title = models.CharField(max_length=30, null=True, blank=True)
    address = models.CharField(max_length=60, null=True, blank=True)
    city = models.CharField(max_length=15, null=True, blank=True)
    region = models.CharField(max_length=15, null=True, blank=True)
    postal_code = models.CharField(max_length=10, null=True, blank=True)
    country = models.CharField(max_length=15, null=True, blank=True)
    phone = models.CharField(max_length=24, null=True, blank=True)
    fax = models.CharField(max_length=24, null=True, blank=True)
    homepage = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "suppliers"
        managed = False
        verbose_name_plural = "suppliers"

    def __str__(self) -> str:
        return self.company_name

    def get_absolute_url(self) -> str:
        return reverse("supplier", args=[self.pk])

    @property
    def homepage_name(self) -> str:
        """Name of the homepage. Microsoft Access stored it as ``name#address#``."""
        name, _, address = (self.homepage or "").partition("#")
        return name or address.strip("#")

    @property
    def homepage_address(self) -> str:
        """Web address of the homepage, or nothing when the field holds only a file name."""
        address = self.homepage or ""
        if not address.startswith(WEB_ADDRESS_STARTS):
            address = address.partition("#")[2].strip("#")
        return address if address.startswith(WEB_ADDRESS_STARTS) else ""


class Category(models.Model):
    """Product category (e.g. Beverages, Condiments)."""

    category_id = models.SmallIntegerField(primary_key=True)
    category_name = models.CharField(max_length=15)
    description = models.TextField(null=True, blank=True)
    picture = models.BinaryField(null=True, blank=True)

    class Meta:
        db_table = "categories"
        managed = False
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.category_name

    def get_absolute_url(self) -> str:
        return reverse("category", args=[self.pk])


class Product(models.Model):
    """Product sold by the company."""

    product_id = models.SmallIntegerField(primary_key=True)
    product_name = models.CharField(max_length=40)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        db_column="supplier_id",
        null=True,
        blank=True,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        db_column="category_id",
        null=True,
        blank=True,
        related_name="products",
    )
    quantity_per_unit = models.CharField(max_length=20, null=True, blank=True)
    unit_price = PriceField(null=True, blank=True)
    units_in_stock = models.SmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0)]
    )
    units_on_order = models.SmallIntegerField(null=True, blank=True)
    reorder_level = models.SmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(0)]
    )
    discontinued = models.IntegerField(default=0)

    class Meta:
        db_table = "products"
        managed = False
        verbose_name_plural = "products"

    def __str__(self) -> str:
        return self.product_name

    def get_absolute_url(self) -> str:
        return reverse("product", args=[self.pk])

    @property
    def stock_value(self) -> Decimal:
        """What the units in stock are worth at today's price."""
        return (self.unit_price or Decimal(0)) * (self.units_in_stock or 0)


class Customer(models.Model):
    """Customer company."""

    customer_id = models.CharField(primary_key=True, max_length=5)
    company_name = models.CharField(max_length=40)
    contact_name = models.CharField(max_length=30, null=True, blank=True)
    contact_title = models.CharField(max_length=30, null=True, blank=True)
    address = models.CharField(max_length=60, null=True, blank=True)
    city = models.CharField(max_length=15, null=True, blank=True)
    region = models.CharField(max_length=15, null=True, blank=True)
    postal_code = models.CharField(max_length=10, null=True, blank=True)
    country = models.CharField(max_length=15, null=True, blank=True)
    phone = models.CharField(max_length=24, null=True, blank=True)
    fax = models.CharField(max_length=24, null=True, blank=True)

    class Meta:
        db_table = "customers"
        managed = False
        verbose_name_plural = "customers"

    def __str__(self) -> str:
        return self.company_name

    def get_absolute_url(self) -> str:
        return reverse("customer", args=[self.pk])


class Employee(models.Model):
    """Employee of the company."""

    employee_id = models.SmallIntegerField(primary_key=True)
    last_name = models.CharField(max_length=20)
    first_name = models.CharField(max_length=10)
    title = models.CharField(max_length=30, null=True, blank=True)
    title_of_courtesy = models.CharField(max_length=25, null=True, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    address = models.CharField(max_length=60, null=True, blank=True)
    city = models.CharField(max_length=15, null=True, blank=True)
    region = models.CharField(max_length=15, null=True, blank=True)
    postal_code = models.CharField(max_length=10, null=True, blank=True)
    country = models.CharField(max_length=15, null=True, blank=True)
    home_phone = models.CharField(max_length=24, null=True, blank=True)
    extension = models.CharField(max_length=4, null=True, blank=True)
    photo = models.BinaryField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    reports_to = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        db_column="reports_to",
        null=True,
        blank=True,
        related_name="subordinates",
    )
    photo_path = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "employees"
        managed = False
        verbose_name_plural = "employees"

    def __str__(self) -> str:
        return f"{self.title_of_courtesy or ''} {self.full_name}".strip()

    def get_absolute_url(self) -> str:
        return reverse("employee", args=[self.pk])

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def address_lines(self) -> str:
        """The address with real line breaks. Some rows hold a backslash and an n instead."""
        return (self.address or "").replace("\\n", "\n")


class Shipper(models.Model):
    """Shipping company."""

    shipper_id = models.SmallIntegerField(primary_key=True)
    company_name = models.CharField(max_length=40)
    phone = models.CharField(max_length=24, null=True, blank=True)

    class Meta:
        db_table = "shippers"
        managed = False
        verbose_name_plural = "shippers"

    def __str__(self) -> str:
        return self.company_name


class Order(models.Model):
    """Customer order."""

    order_id = models.SmallIntegerField(primary_key=True)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        db_column="customer_id",
        null=True,
        blank=True,
        related_name="orders",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        null=True,
        blank=True,
        related_name="orders",
    )
    order_date = models.DateField(null=True, blank=True)
    required_date = models.DateField(null=True, blank=True)
    shipped_date = models.DateField(null=True, blank=True)
    ship_via = models.ForeignKey(
        Shipper,
        on_delete=models.PROTECT,
        db_column="ship_via",
        null=True,
        blank=True,
        related_name="orders",
    )
    freight = PriceField(null=True, blank=True)
    ship_name = models.CharField(max_length=40, null=True, blank=True)
    ship_address = models.CharField(max_length=60, null=True, blank=True)
    ship_city = models.CharField(max_length=15, null=True, blank=True)
    ship_region = models.CharField(max_length=15, null=True, blank=True)
    ship_postal_code = models.CharField(max_length=10, null=True, blank=True)
    ship_country = models.CharField(max_length=15, null=True, blank=True)

    class Meta:
        db_table = "orders"
        managed = False
        verbose_name_plural = "orders"

    def __str__(self) -> str:
        return f"Order #{self.order_id}"

    def get_absolute_url(self) -> str:
        return reverse("order", args=[self.pk])

    @property
    def status(self) -> OrderStatus:
        """An order is late when it ships, or still waits, after the date the customer asked for."""
        if self.shipped_date:
            is_late = self.required_date and self.shipped_date > self.required_date
            return OrderStatus.SHIPPED_LATE if is_late else OrderStatus.SHIPPED
        is_overdue = self.required_date and self.required_date < timezone.localdate()
        return OrderStatus.OVERDUE if is_overdue else OrderStatus.OPEN


class OrderDetail(models.Model):
    """Line item within an order - product, price, quantity, discount."""

    pk = models.CompositePrimaryKey("order_id", "product_id")
    order = models.ForeignKey(
        Order,
        on_delete=models.PROTECT,
        db_column="order_id",
        related_name="details",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        db_column="product_id",
        related_name="order_details",
    )
    unit_price = PriceField()
    quantity = models.SmallIntegerField()
    discount = models.FloatField(default=0)

    class Meta:
        db_table = "order_details"
        managed = False
        verbose_name = "order detail"
        verbose_name_plural = "order details"

    def __str__(self) -> str:
        return f"Order #{self.order_id} - {self.product}"

    @property
    def discount_percent(self) -> Decimal:
        return Decimal(str(self.discount)) * 100

    @property
    def line_total(self) -> Decimal:
        """Revenue for this line item after discount, in whole cents like on the invoice."""
        price_share = 1 - Decimal(str(self.discount))
        return to_cents(self.unit_price * self.quantity * price_share)


class CustomerDemographic(models.Model):
    """Customer demographic type."""

    customer_type_id = models.CharField(primary_key=True, max_length=5)
    customer_desc = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "customer_demographics"
        managed = False
        verbose_name_plural = "customer demographics"

    def __str__(self) -> str:
        return self.customer_type_id


class CustomerCustomerDemo(models.Model):
    """Many-to-many link between customers and demographics."""

    pk = models.CompositePrimaryKey("customer_id", "customer_type_id")
    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        db_column="customer_id",
    )
    customer_type = models.ForeignKey(
        CustomerDemographic,
        on_delete=models.PROTECT,
        db_column="customer_type_id",
    )

    class Meta:
        db_table = "customer_customer_demo"
        managed = False

    def __str__(self) -> str:
        return f"{self.customer_id} - {self.customer_type_id}"


class Region(models.Model):
    """Geographic region."""

    region_id = models.SmallIntegerField(primary_key=True)
    region_description = models.CharField(max_length=60)

    class Meta:
        db_table = "region"
        managed = False
        verbose_name_plural = "regions"

    def __str__(self) -> str:
        return self.region_description


class Territory(models.Model):
    """Sales territory."""

    territory_id = models.CharField(max_length=20, primary_key=True)
    territory_description = models.CharField(max_length=60)
    region = models.ForeignKey(
        Region,
        on_delete=models.PROTECT,
        db_column="region_id",
        related_name="territories",
    )

    class Meta:
        db_table = "territories"
        managed = False
        verbose_name_plural = "territories"

    def __str__(self) -> str:
        return self.territory_description


class EmployeeTerritory(models.Model):
    """Many-to-many link between employees and territories."""

    pk = models.CompositePrimaryKey("employee_id", "territory_id")
    employee = models.ForeignKey(
        Employee,
        on_delete=models.PROTECT,
        db_column="employee_id",
        related_name="territories",
    )
    territory = models.ForeignKey(
        Territory,
        on_delete=models.PROTECT,
        db_column="territory_id",
        related_name="employees",
    )

    class Meta:
        db_table = "employee_territories"
        managed = False

    def __str__(self) -> str:
        return f"{self.employee} - {self.territory}"


class UsState(models.Model):
    """US state reference data."""

    state_id = models.SmallIntegerField(primary_key=True)
    state_name = models.CharField(max_length=100, null=True, blank=True)
    state_abbr = models.CharField(max_length=2, null=True, blank=True)
    state_region = models.CharField(max_length=50, null=True, blank=True)

    class Meta:
        db_table = "us_states"
        managed = False
        verbose_name = "US state"
        verbose_name_plural = "US states"

    def __str__(self) -> str:
        return self.state_name or str(self.state_id)


# ---------------------------------------------------------------------------
# Application-managed models (managed = True)
# ---------------------------------------------------------------------------


class ProductList(models.Model):
    """User-created product wish-list / collection."""

    product_list_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="product_lists",
    )
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "product_lists"
        managed = True
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} - {self.user.username}"


class ProductListEntry(models.Model):
    """Single product entry within a ProductList."""

    entry_id = models.AutoField(primary_key=True)
    product_list = models.ForeignKey(
        ProductList,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="list_entries",
    )
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "product_list_entries"
        managed = True
        constraints = [
            models.UniqueConstraint(
                fields=["product_list", "product"],
                name="unique_product_in_list",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product_list.name} - {self.product.product_name}"

    @property
    def line_total(self) -> Decimal:
        """Price of this many units at today's price."""
        return (self.product.unit_price or Decimal(0)) * self.quantity


class PlacedOrder(models.Model):
    """Marks an order that was placed on this site, unlike the sample orders of Northwind."""

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="placement",
    )
    placed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="placed_orders",
    )
    placed_at = models.DateTimeField(auto_now_add=True)
    origin = models.CharField(max_length=10, choices=Origin, db_default=Origin.STAFF)

    class Meta:
        db_table = "placed_orders"
        ordering = ["-placed_at"]

    def __str__(self) -> str:
        return str(self.order)


class CancelledOrder(models.Model):
    """What is left of an order that was cancelled. The order itself is removed."""

    order_id = models.SmallIntegerField(primary_key=True)
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        null=True,
        related_name="cancelled_orders",
    )
    order_date = models.DateField(null=True)
    value = models.DecimalField(max_digits=14, decimal_places=2)
    cancelled_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="cancelled_orders",
    )
    cancelled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "cancelled_orders"
        ordering = ["-cancelled_at"]

    def __str__(self) -> str:
        return f"Order #{self.order_id}"
