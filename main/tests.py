"""
Comprehensive tests for the Northwind main application.

Run with::

    python manage.py test main --settings=northwind.test_settings -v2
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import resolve, reverse

from . import services
from .forms import LoginForm, ProductSelectionForm, RegisterForm
from .models import (
    Category,
    Customer,
    CustomerDemographic,
    Employee,
    Order,
    OrderDetail,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    Shipper,
    Supplier,
    Territory,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_supplier(**kwargs) -> Supplier:
    defaults = {
        "supplier_id": 1,
        "company_name": "Test Supplier",
        "contact_name": "John Doe",
        "country": "Norway",
    }
    defaults.update(kwargs)
    return Supplier.objects.create(**defaults)


def _create_category(**kwargs) -> Category:
    defaults = {"category_id": 1, "category_name": "Beverages"}
    defaults.update(kwargs)
    return Category.objects.create(**defaults)


def _create_product(supplier=None, category=None, **kwargs) -> Product:
    if supplier is None:
        supplier = _create_supplier()
    if category is None:
        category = _create_category()
    defaults = {
        "product_id": 1,
        "product_name": "Test Product",
        "supplier": supplier,
        "category": category,
        "unit_price": Decimal("19.99"),
        "units_in_stock": 100,
        "units_on_order": 10,
        "reorder_level": 20,
        "discontinued": 0,
    }
    defaults.update(kwargs)
    return Product.objects.create(**defaults)


def _create_customer(**kwargs) -> Customer:
    defaults = {
        "customer_id": "TSTCO",
        "company_name": "Test Company",
        "contact_name": "Jane Doe",
        "country": "Norway",
    }
    defaults.update(kwargs)
    return Customer.objects.create(**defaults)


def _create_employee(**kwargs) -> Employee:
    defaults = {
        "employee_id": 1,
        "last_name": "Doe",
        "first_name": "John",
        "title": "Sales Rep",
        "title_of_courtesy": "Mr.",
    }
    defaults.update(kwargs)
    return Employee.objects.create(**defaults)


def _create_shipper(**kwargs) -> Shipper:
    defaults = {
        "shipper_id": 1,
        "company_name": "Test Shipper",
        "phone": "123-456",
    }
    defaults.update(kwargs)
    return Shipper.objects.create(**defaults)


def _create_order(customer=None, employee=None, shipper=None, **kwargs) -> Order:
    if customer is None:
        customer = _create_customer()
    if employee is None:
        employee = _create_employee()
    if shipper is None:
        shipper = _create_shipper()
    defaults = {
        "order_id": 1,
        "customer": customer,
        "employee": employee,
        "ship_via": shipper,
        "order_date": "1997-01-01",
        "required_date": "1997-01-15",
        "shipped_date": "1997-01-05",
        "freight": Decimal("25.00"),
    }
    defaults.update(kwargs)
    return Order.objects.create(**defaults)


def _create_order_detail(order=None, product=None, **kwargs) -> OrderDetail:
    if order is None:
        order = _create_order()
    if product is None:
        product = _create_product()
    defaults = {
        "order": order,
        "product": product,
        "unit_price": Decimal("19.99"),
        "quantity": 10,
        "discount": 0.0,
    }
    defaults.update(kwargs)
    return OrderDetail.objects.create(**defaults)


def _create_user(username="testuser", password="testpass123") -> User:
    return User.objects.create_user(username=username, password=password)


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class SupplierModelTest(TestCase):
    def test_str(self):
        supplier = _create_supplier()
        self.assertEqual(str(supplier), "Test Supplier")

    def test_nullable_fields(self):
        s = Supplier.objects.create(supplier_id=99, company_name="Minimal")
        self.assertIsNone(s.contact_name)
        self.assertIsNone(s.city)


class CategoryModelTest(TestCase):
    def test_str(self):
        cat = _create_category()
        self.assertEqual(str(cat), "Beverages")


class ProductModelTest(TestCase):
    def test_str(self):
        product = _create_product()
        self.assertEqual(str(product), "Test Product")

    def test_supplier_relationship(self):
        supplier = _create_supplier()
        product = _create_product(supplier=supplier)
        self.assertEqual(product.supplier, supplier)
        self.assertIn(product, supplier.products.all())

    def test_category_relationship(self):
        category = _create_category()
        product = _create_product(category=category)
        self.assertEqual(product.category, category)
        self.assertIn(product, category.products.all())


class CustomerModelTest(TestCase):
    def test_str(self):
        customer = _create_customer()
        self.assertEqual(str(customer), "Test Company")


class EmployeeModelTest(TestCase):
    def test_str_with_courtesy(self):
        emp = _create_employee()
        self.assertEqual(str(emp), "Mr. John Doe")

    def test_str_without_courtesy(self):
        emp = _create_employee(title_of_courtesy=None)
        self.assertEqual(str(emp), "John Doe")

    def test_reports_to_self_reference(self):
        boss = _create_employee(employee_id=1)
        subordinate = _create_employee(employee_id=2, reports_to=boss)
        self.assertEqual(subordinate.reports_to, boss)
        self.assertIn(subordinate, boss.subordinates.all())


class ShipperModelTest(TestCase):
    def test_str(self):
        shipper = _create_shipper()
        self.assertEqual(str(shipper), "Test Shipper")


class OrderModelTest(TestCase):
    def test_str(self):
        order = _create_order()
        self.assertEqual(str(order), "Order #1")

    def test_customer_relationship(self):
        customer = _create_customer()
        order = _create_order(customer=customer)
        self.assertEqual(order.customer, customer)
        self.assertIn(order, customer.orders.all())


class OrderDetailModelTest(TestCase):
    def test_str(self):
        supplier = _create_supplier()
        category = _create_category()
        product = _create_product(supplier=supplier, category=category)
        order = _create_order()
        detail = _create_order_detail(order=order, product=product)
        self.assertIn("Order #1", str(detail))

    def test_line_total_no_discount(self):
        supplier = _create_supplier()
        category = _create_category()
        product = _create_product(supplier=supplier, category=category)
        order = _create_order()
        detail = _create_order_detail(
            order=order,
            product=product,
            unit_price=Decimal("10.00"),
            quantity=5,
            discount=0.0,
        )
        self.assertAlmostEqual(detail.line_total, 50.0)

    def test_line_total_with_discount(self):
        supplier = _create_supplier()
        category = _create_category()
        product = _create_product(supplier=supplier, category=category)
        order = _create_order()
        detail = _create_order_detail(
            order=order,
            product=product,
            unit_price=Decimal("100.00"),
            quantity=2,
            discount=0.25,
        )
        self.assertAlmostEqual(detail.line_total, 150.0)


class CustomerDemographicModelTest(TestCase):
    def test_str(self):
        demo = CustomerDemographic.objects.create(
            customer_type_id="CORP", customer_desc="Corporate"
        )
        self.assertEqual(str(demo), "CORP")


class RegionModelTest(TestCase):
    def test_str(self):
        region = Region.objects.create(region_id=1, region_description="Eastern")
        self.assertEqual(str(region), "Eastern")


class TerritoryModelTest(TestCase):
    def test_str(self):
        region = Region.objects.create(region_id=1, region_description="Eastern")
        terr = Territory.objects.create(
            territory_id="01581", territory_description="Westborough", region=region
        )
        self.assertEqual(str(terr), "Westborough")


class ProductListModelTest(TestCase):
    def test_str(self):
        user = _create_user()
        pl = ProductList.objects.create(user=user, name="Favourites")
        self.assertEqual(str(pl), "Favourites - testuser")

    def test_ordering(self):
        user = _create_user()
        pl1 = ProductList.objects.create(user=user, name="First")
        pl2 = ProductList.objects.create(user=user, name="Second")
        lists = list(ProductList.objects.all())
        # Most recent first
        self.assertEqual(lists[0], pl2)
        self.assertEqual(lists[1], pl1)


class ProductListEntryModelTest(TestCase):
    def test_str(self):
        user = _create_user()
        pl = ProductList.objects.create(user=user, name="My List")
        product = _create_product()
        entry = ProductListEntry.objects.create(product_list=pl, product=product)
        self.assertEqual(str(entry), "My List - Test Product")

    def test_entries_related_name(self):
        user = _create_user()
        pl = ProductList.objects.create(user=user, name="My List")
        product = _create_product()
        ProductListEntry.objects.create(product_list=pl, product=product)
        self.assertEqual(pl.entries.count(), 1)


# ---------------------------------------------------------------------------
# Form tests
# ---------------------------------------------------------------------------


class RegisterFormTest(TestCase):
    def test_valid_form(self):
        form = RegisterForm(data={
            "username": "newuser",
            "email": "new@example.com",
            "password1": "str0ngP@ss!",
            "password2": "str0ngP@ss!",
        })
        self.assertTrue(form.is_valid())

    def test_invalid_email(self):
        form = RegisterForm(data={
            "username": "newuser",
            "email": "",
            "password1": "str0ngP@ss!",
            "password2": "str0ngP@ss!",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_password_mismatch(self):
        form = RegisterForm(data={
            "username": "newuser",
            "email": "new@example.com",
            "password1": "str0ngP@ss!",
            "password2": "different",
        })
        self.assertFalse(form.is_valid())


class LoginFormTest(TestCase):
    def test_valid_form(self):
        form = LoginForm(data={"username": "user", "password": "pass"})
        self.assertTrue(form.is_valid())

    def test_missing_username(self):
        form = LoginForm(data={"password": "pass"})
        self.assertFalse(form.is_valid())

    def test_missing_password(self):
        form = LoginForm(data={"username": "user"})
        self.assertFalse(form.is_valid())


class ProductSelectionFormTest(TestCase):
    def test_valid_form(self):
        product = _create_product()
        form = ProductSelectionForm(data={
            "product": product.pk,
            "list_name": "My List",
        })
        self.assertTrue(form.is_valid())

    def test_list_name_optional(self):
        product = _create_product()
        form = ProductSelectionForm(data={"product": product.pk})
        self.assertTrue(form.is_valid())


# ---------------------------------------------------------------------------
# URL resolution tests
# ---------------------------------------------------------------------------


class URLResolutionTest(TestCase):
    """Verify all named URLs resolve to the correct view functions."""

    def test_home(self):
        url = reverse("home")
        self.assertEqual(url, "/")

    def test_products(self):
        url = reverse("products")
        self.assertEqual(url, "/products/")

    def test_suppliers(self):
        url = reverse("suppliers")
        self.assertEqual(url, "/suppliers/")

    def test_categories(self):
        url = reverse("categories")
        self.assertEqual(url, "/categories/")

    def test_shippers(self):
        url = reverse("shippers")
        self.assertEqual(url, "/shippers/")

    def test_orders(self):
        url = reverse("orders")
        self.assertEqual(url, "/orders/")

    def test_customers(self):
        url = reverse("customers")
        self.assertEqual(url, "/customers/")

    def test_employees(self):
        url = reverse("employees")
        self.assertEqual(url, "/employees/")

    def test_demographics(self):
        url = reverse("demographics")
        self.assertEqual(url, "/demographics/")

    def test_stats_dashboard(self):
        url = reverse("stats-dashboard")
        self.assertEqual(url, "/statistics/")

    def test_stats_employee_sales(self):
        url = reverse("stats-employee-sales")
        self.assertEqual(url, "/statistics/employee-sales/")

    def test_stats_sales_by_category(self):
        url = reverse("stats-sales-by-category")
        self.assertEqual(url, "/statistics/sales-by-category/")

    def test_stats_vendor_revenue(self):
        url = reverse("stats-vendor-revenue")
        self.assertEqual(url, "/statistics/vendor-revenue/")

    def test_stats_monthly_sales(self):
        url = reverse("stats-monthly-sales")
        self.assertEqual(url, "/statistics/monthly-sales/")

    def test_stats_avg_order_value(self):
        url = reverse("stats-avg-order-value")
        self.assertEqual(url, "/statistics/avg-order-value/")

    def test_stats_delivery_times(self):
        url = reverse("stats-delivery-times")
        self.assertEqual(url, "/statistics/delivery-times/")

    def test_stats_top_products(self):
        url = reverse("stats-top-products")
        self.assertEqual(url, "/statistics/top-products/")

    def test_stats_inventory(self):
        url = reverse("stats-inventory")
        self.assertEqual(url, "/statistics/inventory/")

    def test_create_product_list(self):
        url = reverse("create-product-list")
        self.assertEqual(url, "/create-product-list/")

    def test_save_product_list(self):
        url = reverse("save-product-list")
        self.assertEqual(url, "/save-product-list/")

    def test_login(self):
        url = reverse("login")
        self.assertEqual(url, "/login/")

    def test_sign_up(self):
        url = reverse("sign-up")
        self.assertEqual(url, "/sign-up/")


# ---------------------------------------------------------------------------
# View tests — public pages
# ---------------------------------------------------------------------------


class HomeViewTest(TestCase):
    def test_get(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/home.html")


class ProductsViewTest(TestCase):
    def test_get(self):
        _create_product()
        response = self.client.get(reverse("products"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/products_view.html")
        self.assertIn("products", response.context)

    def test_empty(self):
        response = self.client.get(reverse("products"))
        self.assertEqual(response.status_code, 200)


class SuppliersViewTest(TestCase):
    def test_get(self):
        _create_supplier()
        response = self.client.get(reverse("suppliers"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/suppliers_view.html")
        self.assertIn("suppliers", response.context)


class CategoriesViewTest(TestCase):
    def test_get(self):
        _create_category()
        response = self.client.get(reverse("categories"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/categories_view.html")


class ShippersViewTest(TestCase):
    def test_get(self):
        _create_shipper()
        response = self.client.get(reverse("shippers"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/shippers_view.html")
        self.assertIn("shippers", response.context)


# ---------------------------------------------------------------------------
# View tests — authenticated pages (redirect when anonymous)
# ---------------------------------------------------------------------------


class AuthRequiredViewsTest(TestCase):
    """Anonymous users should be redirected to the login page."""

    AUTH_REQUIRED_URLS = [
        "orders",
        "customers",
        "employees",
        "demographics",
        "stats-dashboard",
        "stats-employee-sales",
        "stats-sales-by-category",
        "stats-vendor-revenue",
        "stats-monthly-sales",
        "stats-avg-order-value",
        "stats-delivery-times",
        "stats-top-products",
        "stats-inventory",
        "create-product-list",
    ]

    def test_anonymous_redirects(self):
        for name in self.AUTH_REQUIRED_URLS:
            url = reverse(name)
            response = self.client.get(url)
            self.assertEqual(
                response.status_code,
                302,
                f"{name} should redirect anonymous users (got {response.status_code})",
            )
            self.assertIn("/login/", response.url)


class OrdersViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")

    def test_get_authenticated(self):
        supplier = _create_supplier()
        category = _create_category()
        product = _create_product(supplier=supplier, category=category)
        order = _create_order()
        _create_order_detail(order=order, product=product)
        response = self.client.get(reverse("orders"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/orders_view.html")
        self.assertIn("order_details", response.context)


class CustomersViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")

    def test_get(self):
        _create_customer()
        response = self.client.get(reverse("customers"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/customers_view.html")


class EmployeesViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")

    def test_get(self):
        _create_employee()
        response = self.client.get(reverse("employees"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/employees_view.html")


class DemographicsViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")

    def test_get(self):
        response = self.client.get(reverse("demographics"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/customer_demographics_view.html")


# ---------------------------------------------------------------------------
# View tests — statistics (authenticated)
# ---------------------------------------------------------------------------


class StatisticsViewsTest(TestCase):
    """Verify all statistics views render successfully for authenticated users."""

    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")

        # Create enough data for analytics queries to work
        self.supplier = _create_supplier()
        self.category = _create_category()
        self.product = _create_product(
            supplier=self.supplier, category=self.category
        )
        self.customer = _create_customer()
        self.employee = _create_employee()
        self.shipper = _create_shipper()
        self.order = _create_order(
            customer=self.customer,
            employee=self.employee,
            shipper=self.shipper,
        )
        self.detail = _create_order_detail(
            order=self.order, product=self.product
        )

    def test_dashboard(self):
        response = self.client.get(reverse("stats-dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/statistics/dashboard.html")

    def test_employee_sales(self):
        response = self.client.get(reverse("stats-employee-sales"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_sales_by_category(self):
        response = self.client.get(reverse("stats-sales-by-category"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_vendor_revenue(self):
        response = self.client.get(reverse("stats-vendor-revenue"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_monthly_sales(self):
        response = self.client.get(reverse("stats-monthly-sales"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_avg_order_value(self):
        response = self.client.get(reverse("stats-avg-order-value"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_delivery_times(self):
        response = self.client.get(reverse("stats-delivery-times"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_top_products(self):
        response = self.client.get(reverse("stats-top-products"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)

    def test_inventory(self):
        response = self.client.get(reverse("stats-inventory"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("stats", response.context)


# ---------------------------------------------------------------------------
# View tests — product list management
# ---------------------------------------------------------------------------


class CreateProductListViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")
        self.product = _create_product()

    def test_get(self):
        response = self.client.get(reverse("create-product-list"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "main/product_selection.html")
        self.assertIn("form", response.context)

    def test_add_product_to_session(self):
        response = self.client.post(reverse("create-product-list"), {
            "product": self.product.pk,
            "list_name": "My List",
            "action": "add",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn(self.product.pk, self.client.session["selected_products"])

    def test_save_action_redirects(self):
        response = self.client.post(reverse("create-product-list"), {
            "product": self.product.pk,
            "list_name": "My List",
            "action": "save",
        })
        # save-product-list redirects again to create-product-list
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("save-product-list"), response.url)


class SaveProductListViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.client.login(username="testuser", password="testpass123")
        self.product = _create_product()

    def test_saves_list(self):
        session = self.client.session
        session["selected_products"] = [self.product.pk]
        session["list_name"] = "Test List"
        session.save()

        response = self.client.get(reverse("save-product-list"))
        self.assertRedirects(response, reverse("create-product-list"))

        self.assertEqual(ProductList.objects.count(), 1)
        pl = ProductList.objects.first()
        self.assertEqual(pl.name, "Test List")
        self.assertEqual(pl.user, self.user)
        self.assertEqual(pl.entries.count(), 1)

    def test_empty_session_no_save(self):
        response = self.client.get(reverse("save-product-list"))
        self.assertRedirects(response, reverse("create-product-list"))
        self.assertEqual(ProductList.objects.count(), 0)

    def test_auto_name_when_blank(self):
        session = self.client.session
        session["selected_products"] = [self.product.pk]
        session["list_name"] = ""
        session.save()

        self.client.get(reverse("save-product-list"))
        pl = ProductList.objects.first()
        self.assertTrue(pl.name.startswith("product-list-"))


# ---------------------------------------------------------------------------
# View tests — authentication views
# ---------------------------------------------------------------------------


class SignUpViewTest(TestCase):
    def test_get(self):
        response = self.client.get(reverse("sign-up"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/sign_up.html")

    def test_valid_registration(self):
        response = self.client.post(reverse("sign-up"), {
            "username": "newuser",
            "email": "new@example.com",
            "password1": "str0ngP@ss!",
            "password2": "str0ngP@ss!",
        })
        self.assertRedirects(response, "/")
        self.assertTrue(User.objects.filter(username="newuser").exists())

    def test_invalid_registration(self):
        response = self.client.post(reverse("sign-up"), {
            "username": "",
            "email": "bad",
            "password1": "short",
            "password2": "different",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="").exists())


class LoginViewTest(TestCase):
    def setUp(self):
        self.user = _create_user()

    def test_get(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")

    def test_valid_login(self):
        response = self.client.post(reverse("login"), {
            "username": "testuser",
            "password": "testpass123",
        })
        self.assertRedirects(response, "/")

    def test_invalid_login(self):
        response = self.client.post(reverse("login"), {
            "username": "testuser",
            "password": "wrongpassword",
        })
        self.assertEqual(response.status_code, 200)


# ---------------------------------------------------------------------------
# Service layer tests
# ---------------------------------------------------------------------------


class ServiceListingTests(TestCase):
    """Test the basic listing service functions."""

    def setUp(self):
        self.supplier = _create_supplier()
        self.category = _create_category()
        self.product = _create_product(
            supplier=self.supplier, category=self.category
        )
        self.customer = _create_customer()
        self.employee = _create_employee()
        self.shipper = _create_shipper()
        self.order = _create_order(
            customer=self.customer,
            employee=self.employee,
            shipper=self.shipper,
        )
        _create_order_detail(order=self.order, product=self.product)

    def test_get_all_products(self):
        qs = services.get_all_products()
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first().product_name, "Test Product")

    def test_get_all_orders(self):
        qs = services.get_all_orders()
        self.assertEqual(qs.count(), 1)

    def test_get_order_lines(self):
        qs = services.get_order_lines()
        self.assertEqual(qs.count(), 1)

    def test_get_all_suppliers(self):
        qs = services.get_all_suppliers()
        self.assertEqual(qs.count(), 1)

    def test_get_all_customers(self):
        qs = services.get_all_customers()
        self.assertEqual(qs.count(), 1)

    def test_get_all_employees(self):
        qs = services.get_all_employees()
        self.assertEqual(qs.count(), 1)

    def test_get_all_shippers(self):
        qs = services.get_all_shippers()
        self.assertEqual(qs.count(), 1)

    def test_get_all_categories(self):
        qs = services.get_all_categories()
        self.assertEqual(qs.count(), 1)


class ServiceAnalyticsTests(TestCase):
    """Test analytics/statistics service functions."""

    def setUp(self):
        self.supplier = _create_supplier()
        self.category = _create_category()
        self.product = _create_product(
            supplier=self.supplier, category=self.category
        )
        self.customer = _create_customer()
        self.employee = _create_employee()
        self.shipper = _create_shipper()
        self.order = _create_order(
            customer=self.customer,
            employee=self.employee,
            shipper=self.shipper,
        )
        _create_order_detail(
            order=self.order,
            product=self.product,
            unit_price=Decimal("10.00"),
            quantity=5,
            discount=0.0,
        )

    def test_employee_sales_stats(self):
        stats = list(services.employee_sales_stats())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["first_name"], "John")
        self.assertEqual(stats[0]["total_orders"], 1)

    def test_sales_by_category(self):
        stats = list(services.sales_by_category())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["category_name"], "Beverages")
        self.assertEqual(stats[0]["total_quantity"], 5)

    def test_vendor_revenue(self):
        stats = list(services.vendor_revenue())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["company_name"], "Test Supplier")

    def test_monthly_sales(self):
        stats = list(services.monthly_sales())
        self.assertGreaterEqual(len(stats), 1)
        self.assertEqual(stats[0]["order_count"], 1)

    def test_avg_order_value_per_customer(self):
        stats = list(services.avg_order_value_per_customer())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["company_name"], "Test Company")
        self.assertEqual(stats[0]["order_count"], 1)

    def test_delivery_times_per_shipper(self):
        stats = list(services.delivery_times_per_shipper())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["company_name"], "Test Shipper")

    def test_top_products(self):
        stats = list(services.top_products(limit=10))
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["product_name"], "Test Product")

    def test_inventory_summary(self):
        stats = list(services.inventory_summary())
        self.assertEqual(len(stats), 1)
        self.assertEqual(stats[0]["product_name"], "Test Product")
        self.assertEqual(stats[0]["units_in_stock"], 100)
