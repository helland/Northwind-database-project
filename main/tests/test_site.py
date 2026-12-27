"""Tests for things that hold for every page: who may see it, links, files, queries and errors."""

from __future__ import annotations

from collections.abc import Iterator
from unittest import mock
from urllib.parse import urljoin

from django.contrib.auth.models import Group
from django.db import connection
from django.http import HttpResponse
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from account.urls import urlpatterns as account_addresses
from portal.models import QuoteLine
from portal.services import access
from portal.tests.factories import create_buyer, create_quote, make_offer
from portal.urls import urlpatterns as portal_addresses
from stock.models import PurchaseLine
from stock.services import ledger
from stock.tests.factories import create_purchase
from stock.urls import urlpatterns as stock_addresses

from ..models import (
    Customer,
    CustomerDemographic,
    EmployeeTerritory,
    Order,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    Territory,
)
from ..roles import create_roles
from ..urls import urlpatterns as main_addresses
from ..views.reports import REPORTS
from .factories import (
    create_customer,
    create_employee,
    create_line,
    create_order,
    create_product,
    create_sales,
    create_supplier,
    create_user,
)
from .page_reader import read_files, read_links

ALL_ROLES = ("Sales", "Purchasing", "Warehouse")

PUBLIC_PAGES = {
    "home", "search", "products", "product", "suppliers", "supplier", "categories", "category",
    "shippers", "login", "logout", "sign-up", "join-portal",
}
PAGES_FOR_EVERY_ACCOUNT = {"password-change", *(page.name for page in account_addresses)}
PAGES_FOR_CUSTOMERS = {
    page.name for page in portal_addresses if str(page.pattern).startswith("portal/")
}


class AccessTest(TestCase):
    def _answers(self, *, leave_out: set[str]) -> Iterator[tuple[str, HttpResponse]]:
        """The address and the answer of every other page, opened and sent."""
        for page in main_addresses + account_addresses + stock_addresses + portal_addresses:
            if page.name in leave_out:
                continue
            address = reverse(page.name, kwargs=dict.fromkeys(page.pattern.converters, 1))
            for method in ("get", "post"):
                with self.subTest(page=page.name, method=method):
                    yield address, getattr(self.client, method)(address)

    def test_every_page_that_is_not_public_asks_a_visitor_to_sign_in(self):
        for address, response in self._answers(leave_out=PUBLIC_PAGES):
            self.assertRedirects(response, f"/login/?next={address}")

    def test_an_account_can_not_open_the_pages_of_others(self):
        ordinary = PUBLIC_PAGES | PAGES_FOR_EVERY_ACCOUNT
        accounts = [
            (create_user("someone", roles=()), ordinary),
            (create_buyer(create_customer()), ordinary | PAGES_FOR_CUSTOMERS),
            (create_user("manager", roles=ALL_ROLES), ordinary | self._office_pages()),
        ]
        for account, own_pages in accounts:
            self.client.force_login(account)
            for _, response in self._answers(leave_out=own_pages):
                self.assertEqual(response.status_code, 403, account)

    @staticmethod
    def _office_pages() -> set[str]:
        pages = main_addresses + stock_addresses + portal_addresses
        return {page.name for page in pages} - PAGES_FOR_CUSTOMERS


class LinksTest(TestCase):
    """Follows every link on the site, the way a search engine does."""

    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.manager = create_user("manager", roles=ALL_ROLES)
        region = Region.objects.create(region_id=1, region_description="Eastern")
        territory = Territory.objects.create(
            territory_id="01581", territory_description="Westboro", region=region
        )
        EmployeeTerritory.objects.create(employee_id=1, territory=territory)
        favourites = ProductList.objects.create(user=cls.manager, name="Favourites")
        ProductListEntry.objects.create(product_list=favourites, product_id=1)
        chai = Product.objects.get(pk=1)
        cls.purchase = create_purchase({chai: 10})
        alfreds = Customer.objects.get(pk="ALFKI")
        cls.buyer = create_buyer(alfreds)
        cls.quote = create_quote(alfreds, {chai: 5})
        make_offer(cls.quote, cls.manager)

    def _follow_all_links(self) -> dict[str, int]:
        """Every address that can be reached from the front page, with its answer."""
        answers: dict[str, int] = {}
        to_visit = ["/"]
        while to_visit:
            address = to_visit.pop()
            # The front page sends a customer on to the portal
            response = self.client.get(address, follow=address == "/")
            answers[address] = response.status_code
            if response["Content-Type"].startswith("text/html"):
                to_visit += {
                    target
                    for link in read_links(response)
                    if not link.startswith("#")
                    and (target := urljoin(address, link)).startswith("/")
                    and target not in answers
                } - set(to_visit)
        return answers

    def test_no_link_is_broken(self):
        pages_to_find = [
            (None, {"/products/4/", "/sign-up/"}),
            (create_user(roles=()), {"/products/4/", "/account/product-lists/"}),
            (
                self.buyer,
                {
                    "/portal/orders/3/", "/portal/orders/new/?again=3", "/portal/orders/new/?product=1",
                    f"/portal/quotes/{self.quote.pk}/",
                },
            ),
            (
                self.manager,
                {
                    "/orders/new/", "/orders/4/", "/products/1/stock/", "/purchases/new/2/",
                    self.purchase.get_absolute_url(), self.quote.get_absolute_url(),
                    "/customers/ALFKI/portal/",
                },
            ),
        ]
        for user, pages in pages_to_find:
            with self.subTest(user=user):
                if user:
                    self.client.force_login(user)
                answers = self._follow_all_links()
                self.assertLessEqual(pages, answers.keys())
                self.assertEqual({page: answer for page, answer in answers.items() if answer != 200}, {})

    def test_every_script_and_style_sheet_is_there(self):
        self.client.force_login(self.manager)
        files = {
            file
            for page in ("/", "/orders/new/", "/statistics/", "/statistics/inventory/", "/products/1/stock/")
            for file in read_files(self.client.get(page))
        }
        self.assertIn("/static/charts.js", files)
        for file in files:
            with self.subTest(file=file):
                self.assertEqual(self.client.get(file).status_code, 200)


class QueriesTest(TestCase):
    PAGES = (
        "/products/", "/products/1/", "/suppliers/", "/suppliers/1/", "/categories/",
        "/categories/1/", "/shippers/", "/search/?q=e", "/orders/", "/orders/1/", "/orders/new/",
        "/customers/", "/customers/ALFKI/", "/demographics/", "/employees/", "/employees/1/",
        "/organisation/", "/statistics/", "/account/product-lists/",
        "/account/product-lists/list-details/1/", "/", "/purchases/", "/purchases/what-to-buy/",
        "/purchases/new/1/", "/products/1/stock/", "/quotes/", "/customers/ALFKI/portal/",
    )
    PAGES_OF_THE_CUSTOMER = (
        "/portal/", "/portal/orders/", "/portal/orders/3/", "/portal/orders/new/",
        "/portal/orders/new/?again=3", "/portal/quotes/", "/portal/quotes/new/", "/products/1/",
    )

    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.manager = create_user("manager", roles=ALL_ROLES)
        cls.region = Region.objects.create(region_id=1, region_description="Eastern")
        cls.product_list = ProductList.objects.create(product_list_id=1, user=cls.manager, name="First")
        cls.chai = Product.objects.get(pk=1)
        cls.purchase = create_purchase({cls.chai: 10})
        cls.alfreds = Customer.objects.get(pk="ALFKI")
        cls.buyer = create_buyer(cls.alfreds)
        cls.quote = create_quote(cls.alfreds, {cls.chai: 5})
        make_offer(cls.quote, cls.manager)
        cls._add_rows("1")

    @classmethod
    def _add_rows(cls, number: str) -> None:
        """One more of everything, next to what is there already."""
        product = create_product(product_name=f"Gelée {number}", supplier=create_supplier())
        create_product(product_name=f"Gumbo {number}", supplier_id=1, units_in_stock=0)
        create_purchase({product: 10, cls.chai: 10})
        PurchaseLine.objects.create(purchase=cls.purchase, product=product, quantity=5)
        ledger.count_stock(cls.chai.pk, int(number), counted_by=cls.manager)
        customer = create_customer(customer_id=f"NEW{number}")
        team_member = create_employee(reports_to_id=1)
        for buyer in (customer.pk, "ALFKI"):
            order = create_order(customer_id=buyer, employee=team_member, shipped_date=None)
            create_line(order, product)
        create_line(create_order(employee_id=1), product)
        territory = Territory.objects.create(
            territory_id=number, territory_description="Westboro", region=cls.region
        )
        for employee_id in (1, team_member.pk):
            EmployeeTerritory.objects.create(employee_id=employee_id, territory=territory)
        CustomerDemographic.objects.create(customer_type_id=number)
        ProductListEntry.objects.create(product_list=cls.product_list, product=product)
        ProductList.objects.create(user=cls.manager, name=f"Another {number}")
        create_line(Order.objects.get(pk=3), product)
        create_buyer(cls.alfreds, f"buyer {number}")
        access.invite(cls.alfreds, invited_by=cls.manager)
        create_quote(cls.alfreds, {product: 5, cls.chai: 5})
        QuoteLine.objects.create(quote=cls.quote, product=product, quantity=1, offered_price=1)

    def _count_queries(self) -> dict[tuple[str, str], int]:
        """The number of queries for each page, by account and address."""
        reports = (reverse(report.url_name) for report in REPORTS)
        details = (self.purchase.get_absolute_url(), self.quote.get_absolute_url())
        pages = {
            self.manager: (*self.PAGES, *reports, *details),
            self.buyer: (*self.PAGES_OF_THE_CUSTOMER, f"/portal/quotes/{self.quote.pk}/"),
        }
        counts = {}
        for account, addresses in pages.items():
            self.client.force_login(account)
            for address in addresses:
                with CaptureQueriesContext(connection) as queries:
                    self.assertEqual(self.client.get(address).status_code, 200)
                counts[account.username, address] = len(queries)
        return counts

    def test_more_rows_do_not_mean_more_queries(self):
        before = self._count_queries()
        self._add_rows("2")
        self._add_rows("3")
        self.assertEqual(self._count_queries(), before)


class ErrorPagesTest(TestCase):
    def test_an_address_that_does_not_exist(self):
        response = self.client.get("/nothing-here/")
        self.assertContains(response, "There is nothing at this address.", status_code=404)
        self.assertContains(response, "Suppliers", status_code=404)

    def test_something_the_account_may_not_do(self):
        self.client.force_login(create_user())
        response = self.client.get("/orders/new/")
        self.assertContains(response, "Your account doesn't have the right to do this.", status_code=403)

    def test_a_crash_shows_a_page_that_does_not_need_the_database(self):
        self.client.raise_request_exception = False
        # No request makes a page crash, so the crash has to be put in
        crash = mock.patch("main.views.pages.render", side_effect=RuntimeError)
        with crash, self.assertLogs("django.request"), self.assertNumQueries(0):
            response = self.client.get("/")
        self.assertContains(response, "The site couldn't show this page.", status_code=500)


class RolesTest(TestCase):
    def _permissions(self, role: str) -> set[str]:
        return set(Group.objects.get(name=role).permissions.values_list("codename", flat=True))

    def test_the_roles_are_there_from_the_start(self):
        roles = {
            "Office": {"view_order"},
            "Sales": {
                "view_order", "add_placedorder", "delete_placedorder",
                "add_customeraccess", "delete_customeraccess", "change_quote",
            },
            "Purchasing": {"view_order", "add_purchase", "delete_purchase"},
            "Warehouse": {
                "view_order", "change_placedorder", "change_purchase", "add_stockmovement",
            },
        }
        for role, permissions in roles.items():
            with self.subTest(role=role):
                self.assertEqual(self._permissions(role), permissions)

    def test_an_update_keeps_what_an_administrator_changed(self):
        Group.objects.get(name="Warehouse").permissions.get(codename="change_purchase").group_set.clear()
        Group.objects.get(name="Office").delete()
        create_roles(using="default")
        self.assertEqual(
            self._permissions("Warehouse"), {"view_order", "change_placedorder", "add_stockmovement"}
        )
        self.assertEqual(self._permissions("Office"), {"view_order"})
