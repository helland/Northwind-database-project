"""
Rows for the tests.

Each function fills in what a test doesn't care about. A new row gets the next free number, and a
product or order without a supplier, customer and so on gets the first one there is.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import Group, User
from django.db.models import Max, Model

from ..models import (
    Category,
    Customer,
    Employee,
    Order,
    OrderDetail,
    Product,
    Shipper,
    Supplier,
)

PASSWORD = "testpass123"


def create_user(
    username: str = "testuser", *, roles: tuple[str, ...] = ("Office",), **values: Any
) -> User:
    """An account that sees the office pages, unless it gets other roles or none."""
    user = User.objects.create_user(username=username, password=PASSWORD, **values)
    user.groups.set(Group.objects.filter(name__in=roles))
    return user


def create_supplier(**values: Any) -> Supplier:
    defaults = {
        "supplier_id": _next_number(Supplier),
        "company_name": "Test Supplier",
        "contact_name": "John Doe",
        "country": "Norway",
    }
    return Supplier.objects.create(**defaults | values)


def create_category(**values: Any) -> Category:
    defaults = {"category_id": _next_number(Category), "category_name": "Beverages"}
    return Category.objects.create(**defaults | values)


def create_product(**values: Any) -> Product:
    defaults = {
        "product_id": _next_number(Product),
        "product_name": "Test Product",
        "unit_price": Decimal("19.99"),
        "units_in_stock": 100,
        "units_on_order": 10,
        "reorder_level": 20,
        "discontinued": 0,
    }
    if "supplier" not in values:
        defaults["supplier"] = Supplier.objects.first() or create_supplier()
    if "category" not in values:
        defaults["category"] = Category.objects.first() or create_category()
    return Product.objects.create(**defaults | values)


def create_customer(**values: Any) -> Customer:
    defaults = {
        "customer_id": "TSTCO",
        "company_name": "Test Company",
        "contact_name": "Jane Doe",
        "country": "Norway",
    }
    return Customer.objects.create(**defaults | values)


def create_employee(**values: Any) -> Employee:
    defaults = {
        "employee_id": _next_number(Employee),
        "last_name": "Doe",
        "first_name": "John",
        "title": "Sales Rep",
        "title_of_courtesy": "Mr.",
    }
    return Employee.objects.create(**defaults | values)


def create_shipper(**values: Any) -> Shipper:
    defaults = {
        "shipper_id": _next_number(Shipper),
        "company_name": "Test Shipper",
        "phone": "123-456",
    }
    return Shipper.objects.create(**defaults | values)


def create_order(**values: Any) -> Order:
    defaults = {
        "order_id": _next_number(Order),
        "order_date": date(1997, 1, 1),
        "required_date": date(1997, 1, 15),
        "shipped_date": date(1997, 1, 5),
        "freight": Decimal("25.00"),
    }
    if "customer" not in values:
        defaults["customer"] = Customer.objects.first() or create_customer()
    if "employee" not in values:
        defaults["employee"] = Employee.objects.first() or create_employee()
    if "ship_via" not in values:
        defaults["ship_via"] = Shipper.objects.first() or create_shipper()
    return Order.objects.create(**defaults | values)


def create_line(order: Order, product: Product, **values: Any) -> OrderDetail:
    defaults = {"unit_price": product.unit_price, "quantity": 10, "discount": 0}
    return OrderDetail.objects.create(order=order, product=product, **defaults | values)


def create_sales() -> None:
    """
    Four orders in two years, for the statistics.

    The amounts are rounded per order line. Rounded at the end they would add up to 670.48.

    ===== =========== ============== =============== ================ ======= ======= =======
    Order Date        Customer       Employee        Shipper          Shipped Freight Value
    ===== =========== ============== =============== ================ ======= ======= =======
    1     10 Jan 1997 Alfreds, DE    Nancy Davolio   Speedy Express   4 days    10.25  168.61
    2     5 Mar 1997  Berglunds, SE  Andrew Fuller   United Package   36 days    5.00   60.85
    3     20 Jan 1998 Alfreds, DE    Andrew Fuller   Speedy Express   2 days    20.00  360.00
    4     2 Mar 1998  Berglunds, SE  Nancy Davolio   Speedy Express   not yet    0.50   81.03
    ===== =========== ============== =============== ================ ======= ======= =======

    Tofu, its category, its supplier and the customer Paris are never in an order.
    """
    beverages = create_category(category_id=1, category_name="Beverages")
    condiments = create_category(category_id=2, category_name="Condiments")
    produce = create_category(category_id=3, category_name="Produce")
    exotic = create_supplier(supplier_id=1, company_name="Exotic Liquids")
    cajun = create_supplier(supplier_id=2, company_name="Cajun Delights")
    mayumi = create_supplier(supplier_id=3, company_name="Mayumi's")

    chai = create_product(
        product_id=1, product_name="Chai", category=beverages, supplier=exotic,
        unit_price=Decimal("18.00"), units_in_stock=39, units_on_order=0, reorder_level=10,
    )
    syrup = create_product(
        product_id=2, product_name="Aniseed Syrup", category=condiments, supplier=exotic,
        unit_price=Decimal("10.00"), units_in_stock=13, units_on_order=70, reorder_level=25,
    )
    gumbo = create_product(
        product_id=3, product_name="Gumbo Mix", category=condiments, supplier=cajun,
        unit_price=Decimal("21.35"), units_in_stock=5, units_on_order=0, reorder_level=5,
    )
    create_product(
        product_id=4, product_name="Tofu", category=produce, supplier=mayumi,
        unit_price=Decimal("23.25"), units_in_stock=2, units_on_order=0, reorder_level=0,
        discontinued=1,
    )

    alfreds = create_customer(customer_id="ALFKI", company_name="Alfreds", country="Germany")
    berglunds = create_customer(customer_id="BERGS", company_name="Berglunds", country="Sweden")
    create_customer(customer_id="PARIS", company_name="Paris", country="France")
    nancy = create_employee(employee_id=1, first_name="Nancy", last_name="Davolio")
    andrew = create_employee(employee_id=2, first_name="Andrew", last_name="Fuller")
    speedy = create_shipper(shipper_id=1, company_name="Speedy Express")
    united = create_shipper(shipper_id=2, company_name="United Package")

    first = create_order(
        order_id=1, customer=alfreds, employee=nancy, ship_via=speedy, freight=Decimal("10.25"),
        order_date=date(1997, 1, 10), required_date=date(1997, 2, 7),
        shipped_date=date(1997, 1, 14),
    )
    create_line(first, chai, unit_price=Decimal("14.40"), quantity=10)
    create_line(first, syrup, unit_price=Decimal("9.65"), quantity=3, discount=0.15)
    second = create_order(
        order_id=2, customer=berglunds, employee=andrew, ship_via=united, freight=Decimal("5.00"),
        order_date=date(1997, 3, 5), required_date=date(1997, 4, 2),
        shipped_date=date(1997, 4, 10),
    )
    create_line(second, gumbo, unit_price=Decimal("21.35"), quantity=3, discount=0.05)
    third = create_order(
        order_id=3, customer=alfreds, employee=andrew, ship_via=speedy, freight=Decimal("20.00"),
        order_date=date(1998, 1, 20), required_date=date(1998, 2, 17),
        shipped_date=date(1998, 1, 22),
    )
    create_line(third, chai, unit_price=Decimal("18.00"), quantity=20)
    fourth = create_order(
        order_id=4, customer=berglunds, employee=nancy, ship_via=speedy, freight=Decimal("0.50"),
        order_date=date(1998, 3, 2), required_date=date(1998, 3, 30), shipped_date=None,
    )
    create_line(fourth, syrup, unit_price=Decimal("10.03"), quantity=7, discount=0.15)
    create_line(fourth, gumbo, unit_price=Decimal("21.35"), quantity=1)


def _next_number(model: type[Model]) -> int:
    return (model.objects.aggregate(highest=Max("pk"))["highest"] or 0) + 1
