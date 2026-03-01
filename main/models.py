"""
Models for the Northwind database.

All Northwind tables use ``managed = False`` since they map to a pre-existing
PostgreSQL database.  Only ``ProductList`` and ``ProductListEntry`` are managed
by Django (user-created data).
"""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import models


# ---------------------------------------------------------------------------
# Northwind core tables (managed = False)
# ---------------------------------------------------------------------------


class Supplier(models.Model):
    """Company that supplies products."""

    supplier_id = models.SmallIntegerField(primary_key=True)
    company_name = models.CharField(max_length=250)
    contact_name = models.CharField(max_length=250, null=True, blank=True)
    contact_title = models.CharField(max_length=250, null=True, blank=True)
    address = models.CharField(max_length=250, null=True, blank=True)
    city = models.CharField(max_length=250, null=True, blank=True)
    region = models.CharField(max_length=250, null=True, blank=True)
    postal_code = models.CharField(max_length=250, null=True, blank=True)
    country = models.CharField(max_length=250, null=True, blank=True)
    phone = models.CharField(max_length=250, null=True, blank=True)
    fax = models.CharField(max_length=250, null=True, blank=True)
    homepage = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "suppliers"
        managed = False
        verbose_name_plural = "suppliers"

    def __str__(self) -> str:
        return self.company_name


class Category(models.Model):
    """Product category (e.g. Beverages, Condiments)."""

    category_id = models.SmallIntegerField(primary_key=True)
    category_name = models.CharField(max_length=250)
    description = models.TextField(null=True, blank=True)
    picture = models.BinaryField(null=True, blank=True)

    class Meta:
        db_table = "categories"
        managed = False
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.category_name


class Product(models.Model):
    """Product sold by the company."""

    product_id = models.SmallIntegerField(primary_key=True)
    product_name = models.CharField(max_length=250)
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.DO_NOTHING,
        db_column="supplier_id",
        null=True,
        blank=True,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.DO_NOTHING,
        db_column="category_id",
        null=True,
        blank=True,
        related_name="products",
    )
    quantity_per_unit = models.CharField(max_length=250, null=True, blank=True)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    units_in_stock = models.SmallIntegerField(null=True, blank=True)
    units_on_order = models.SmallIntegerField(null=True, blank=True)
    reorder_level = models.SmallIntegerField(null=True, blank=True)
    discontinued = models.IntegerField(default=0)

    class Meta:
        db_table = "products"
        managed = False
        verbose_name_plural = "products"

    def __str__(self) -> str:
        return self.product_name


class Customer(models.Model):
    """Customer company."""

    customer_id = models.CharField(primary_key=True, max_length=5)
    company_name = models.CharField(max_length=250)
    contact_name = models.CharField(max_length=250, null=True, blank=True)
    contact_title = models.CharField(max_length=250, null=True, blank=True)
    address = models.CharField(max_length=250, null=True, blank=True)
    city = models.CharField(max_length=250, null=True, blank=True)
    region = models.CharField(max_length=250, null=True, blank=True)
    postal_code = models.CharField(max_length=250, null=True, blank=True)
    country = models.CharField(max_length=250, null=True, blank=True)
    phone = models.CharField(max_length=250, null=True, blank=True)
    fax = models.CharField(max_length=250, null=True, blank=True)

    class Meta:
        db_table = "customers"
        managed = False
        verbose_name_plural = "customers"

    def __str__(self) -> str:
        return self.company_name


class Employee(models.Model):
    """Employee of the company."""

    employee_id = models.SmallIntegerField(primary_key=True)
    last_name = models.CharField(max_length=250)
    first_name = models.CharField(max_length=250)
    title = models.CharField(max_length=250, null=True, blank=True)
    title_of_courtesy = models.CharField(max_length=250, null=True, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    hire_date = models.DateField(null=True, blank=True)
    address = models.CharField(max_length=250, null=True, blank=True)
    city = models.CharField(max_length=250, null=True, blank=True)
    region = models.CharField(max_length=250, null=True, blank=True)
    postal_code = models.CharField(max_length=250, null=True, blank=True)
    country = models.CharField(max_length=250, null=True, blank=True)
    home_phone = models.CharField(max_length=250, null=True, blank=True)
    extension = models.CharField(max_length=250, null=True, blank=True)
    photo = models.BinaryField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    reports_to = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        db_column="reports_to",
        null=True,
        blank=True,
        related_name="subordinates",
    )
    photo_path = models.CharField(max_length=250, null=True, blank=True)

    class Meta:
        db_table = "employees"
        managed = False
        verbose_name_plural = "employees"

    def __str__(self) -> str:
        return f"{self.title_of_courtesy or ''} {self.first_name} {self.last_name}".strip()


class Shipper(models.Model):
    """Shipping company."""

    shipper_id = models.SmallIntegerField(primary_key=True)
    company_name = models.CharField(max_length=250)
    phone = models.CharField(max_length=250, null=True, blank=True)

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
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
        null=True,
        blank=True,
        related_name="orders",
    )
    employee = models.ForeignKey(
        Employee,
        on_delete=models.DO_NOTHING,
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
        on_delete=models.DO_NOTHING,
        db_column="ship_via",
        null=True,
        blank=True,
        related_name="orders",
    )
    freight = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    ship_name = models.CharField(max_length=250, null=True, blank=True)
    ship_address = models.CharField(max_length=250, null=True, blank=True)
    ship_city = models.CharField(max_length=250, null=True, blank=True)
    ship_region = models.CharField(max_length=250, null=True, blank=True)
    ship_postal_code = models.CharField(max_length=250, null=True, blank=True)
    ship_country = models.CharField(max_length=250, null=True, blank=True)

    class Meta:
        db_table = "orders"
        managed = False
        verbose_name_plural = "orders"

    def __str__(self) -> str:
        return f"Order #{self.order_id}"


class OrderDetail(models.Model):
    """Line item within an order - product, price, quantity, discount."""

    order = models.ForeignKey(
        Order,
        on_delete=models.DO_NOTHING,
        db_column="order_id",
        related_name="details",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.DO_NOTHING,
        db_column="product_id",
        related_name="order_details",
    )
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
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
    def line_total(self) -> float:
        """Revenue for this line item after discount."""
        return float(self.unit_price) * self.quantity * (1 - self.discount)


class CustomerDemographic(models.Model):
    """Customer demographic type."""

    customer_type_id = models.CharField(primary_key=True, max_length=250)
    customer_desc = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "customer_demographics"
        managed = False
        verbose_name_plural = "customer demographics"

    def __str__(self) -> str:
        return self.customer_type_id


class CustomerCustomerDemo(models.Model):
    """Many-to-many link between customers and demographics."""

    customer = models.ForeignKey(
        Customer,
        on_delete=models.DO_NOTHING,
        db_column="customer_id",
    )
    customer_type = models.ForeignKey(
        CustomerDemographic,
        on_delete=models.DO_NOTHING,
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
    region_description = models.CharField(max_length=250)

    class Meta:
        db_table = "region"
        managed = False
        verbose_name_plural = "regions"

    def __str__(self) -> str:
        return self.region_description


class Territory(models.Model):
    """Sales territory."""

    territory_id = models.CharField(max_length=250, primary_key=True)
    territory_description = models.CharField(max_length=250)
    region = models.ForeignKey(
        Region,
        on_delete=models.DO_NOTHING,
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

    employee = models.ForeignKey(
        Employee,
        on_delete=models.DO_NOTHING,
        db_column="employee_id",
        related_name="territories",
    )
    territory = models.ForeignKey(
        Territory,
        on_delete=models.DO_NOTHING,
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
    state_name = models.CharField(max_length=250, null=True, blank=True)
    state_abbr = models.CharField(max_length=250, null=True, blank=True)
    state_region = models.CharField(max_length=250, null=True, blank=True)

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
    name = models.CharField(max_length=255, null=True, blank=True)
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

    class Meta:
        db_table = "product_list_entries"
        managed = True

    def __str__(self) -> str:
        return f"{self.product_list.name} - {self.product.product_name}"
