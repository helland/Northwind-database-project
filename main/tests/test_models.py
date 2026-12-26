"""Tests for what the models work out from their own row."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from ..models import (
    CustomerDemographic,
    Employee,
    EmployeeTerritory,
    Order,
    OrderDetail,
    OrderStatus,
    PlacedOrder,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    StockStatus,
    Supplier,
    Territory,
    UsState,
)
from .factories import create_line, create_order, create_product, create_user


class NamesTest(TestCase):
    """What the pages and the admin call a row."""

    def test_every_model_has_a_readable_name(self):
        user = create_user()
        product = create_product()
        order = create_order()
        region = Region.objects.create(region_id=1, region_description="Eastern")
        territory = Territory.objects.create(
            territory_id="01581", territory_description="Westboro", region=region
        )
        favourites = ProductList.objects.create(user=user, name="Favourites")
        names = [
            (product, "Test Product"),
            (product.supplier, "Test Supplier"),
            (product.category, "Beverages"),
            (order, "Order #1"),
            (order.customer, "Test Company"),
            (order.employee, "Mr. John Doe"),
            (order.ship_via, "Test Shipper"),
            (create_line(order, product), "Order #1 - Test Product"),
            (region, "Eastern"),
            (territory, "Westboro"),
            (
                EmployeeTerritory.objects.create(employee=order.employee, territory=territory),
                "Mr. John Doe - Westboro",
            ),
            (CustomerDemographic.objects.create(customer_type_id="CORP"), "CORP"),
            (UsState.objects.create(state_id=1, state_name="Alabama"), "Alabama"),
            (UsState.objects.create(state_id=2), "2"),
            (favourites, "Favourites - testuser"),
            (
                ProductListEntry.objects.create(product_list=favourites, product=product),
                "Favourites - Test Product",
            ),
            (PlacedOrder.objects.create(order=order, placed_by=user), "Order #1"),
        ]
        for row, name in names:
            with self.subTest(model=type(row).__name__):
                self.assertEqual(str(row), name)

    def test_an_employee_without_a_courtesy_title_is_called_by_name(self):
        self.assertEqual(str(Employee(first_name="Nancy", last_name="Davolio")), "Nancy Davolio")


class SupplierTest(SimpleTestCase):
    def test_a_homepage_is_split_into_its_name_and_address(self):
        cases = [
            ("Mayumi's (on the web)#http://example.com/mayumi.htm#", "Mayumi's (on the web)", "http://example.com/mayumi.htm"),
            ("#CAJUN.HTM#", "CAJUN.HTM", ""),
            ("Cheese#javascript:alert(1)#", "Cheese", ""),
            ("https://example.com/cheese#new", "https://example.com/cheese", "https://example.com/cheese#new"),
            (None, "", ""),
        ]
        for homepage, name, address in cases:
            with self.subTest(homepage=homepage):
                supplier = Supplier(homepage=homepage)
                self.assertEqual(supplier.homepage_name, name)
                self.assertEqual(supplier.homepage_address, address)


class ProductTest(SimpleTestCase):
    def test_the_stock_status_counts_what_is_already_on_its_way(self):
        cases = [
            # in stock, on order, reorder level, discontinued
            ((11, 0, 10, 0), StockStatus.IN_STOCK),
            ((10, 0, 10, 0), StockStatus.REORDER),
            ((10, 1, 10, 0), StockStatus.ON_ORDER),
            ((2, 8, 10, 0), StockStatus.REORDER),
            ((0, 0, 0, 0), StockStatus.REORDER),
            ((0, 0, 0, 1), StockStatus.DISCONTINUED),
            ((None, None, None, 0), StockStatus.REORDER),
        ]
        for (in_stock, on_order, reorder_level, discontinued), status in cases:
            product = Product(
                units_in_stock=in_stock,
                units_on_order=on_order,
                reorder_level=reorder_level,
                discontinued=discontinued,
            )
            with self.subTest(in_stock=in_stock, on_order=on_order, reorder_level=reorder_level):
                self.assertEqual(product.stock_status, status)

    def test_the_stock_value_is_zero_when_the_price_or_stock_is_unknown(self):
        self.assertEqual(Product(unit_price=Decimal("2.50"), units_in_stock=4).stock_value, 10)
        self.assertEqual(Product(unit_price=None, units_in_stock=4).stock_value, 0)
        self.assertEqual(Product(unit_price=Decimal("2.50"), units_in_stock=None).stock_value, 0)


class EmployeeTest(SimpleTestCase):
    def test_an_address_gets_real_line_breaks(self):
        employee = Employee(address="507 - 20th Ave. E.\\nApt. 2A")
        self.assertEqual(employee.address_lines, "507 - 20th Ave. E.\nApt. 2A")


class OrderStatusTest(SimpleTestCase):
    def test_a_shipped_order_is_late_from_the_day_after_the_required_date(self):
        required = timezone.localdate()
        cases = [
            (required, required, OrderStatus.SHIPPED),
            (required + timedelta(days=1), required, OrderStatus.SHIPPED_LATE),
            (required, None, OrderStatus.SHIPPED),
        ]
        for shipped_date, required_date, status in cases:
            with self.subTest(shipped_date=shipped_date, required_date=required_date):
                order = Order(shipped_date=shipped_date, required_date=required_date)
                self.assertEqual(order.status, status)

    def test_an_open_order_is_overdue_from_the_day_after_the_required_date(self):
        today = timezone.localdate()
        cases = [
            (today, OrderStatus.OPEN),
            (today - timedelta(days=1), OrderStatus.OVERDUE),
            (None, OrderStatus.OPEN),
        ]
        for required_date, status in cases:
            with self.subTest(required_date=required_date):
                self.assertEqual(Order(required_date=required_date).status, status)


class OrderDetailTest(TestCase):
    def test_a_line_is_rounded_to_whole_cents_with_half_a_cent_going_up(self):
        cases = [
            (Decimal("10.00"), 5, 0, "50.00"),
            (Decimal("100.00"), 2, 0.25, "150.00"),
            (Decimal("14.50"), 1, 0.15, "12.33"),
            (Decimal("9.65"), 3, 0.15, "24.61"),
        ]
        for unit_price, quantity, discount, amount in cases:
            line = OrderDetail(unit_price=unit_price, quantity=quantity, discount=discount)
            with self.subTest(unit_price=unit_price, quantity=quantity, discount=discount):
                self.assertEqual(line.line_total, Decimal(amount))

    def test_a_discount_is_shown_as_the_percentage_that_was_given(self):
        order = create_order()
        create_line(order, create_product(), discount=0.15)
        self.assertEqual(order.details.get().discount_percent, 15)

    def test_the_lines_of_an_order_are_told_apart_by_their_product(self):
        order = create_order()
        chai, syrup = create_product(), create_product()
        create_line(order, chai, quantity=1)
        line = create_line(order, syrup, quantity=2)

        line.quantity = 7
        line.save()

        self.assertEqual(
            dict(order.details.values_list("product_id", "quantity")), {chai.pk: 1, syrup.pk: 7}
        )
