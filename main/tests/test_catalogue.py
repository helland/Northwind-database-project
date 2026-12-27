"""Tests for the public pages: products, suppliers, categories and shippers."""

from __future__ import annotations

from django.test import TestCase

from .factories import (
    create_product,
    create_sales,
    create_shipper,
    create_supplier,
    create_user,
)
from .page_reader import read_links, read_table, read_text


class PublicPagesTest(TestCase):
    """What a visitor sees without signing in."""

    @classmethod
    def setUpTestData(cls):
        create_sales()

    def test_the_list_of_products(self):
        self.assertEqual(
            read_table(self.client.get("/products/")),
            [
                [
                    "ID", "Name", "Supplier", "Category", "Package", "Price",
                    "In stock", "On order", "Reorder level", "Discontinued",
                ],
                ["2", "Aniseed Syrup", "Exotic Liquids", "Condiments", "-", "$10.00", "13", "70", "25", "No"],
                ["1", "Chai", "Exotic Liquids", "Beverages", "-", "$18.00", "39", "0", "10", "No"],
                ["3", "Gumbo Mix", "Cajun Delights", "Condiments", "-", "$21.35", "5", "0", "5", "No"],
                ["4", "Tofu", "Mayumi's", "Produce", "-", "$23.25", "2", "0", "0", "Yes"],
            ],
        )

    def test_the_other_lists(self):
        tables = {
            "/suppliers/": [
                ["ID", "Company", "Contact", "Title", "City", "Country", "Phone"],
                ["2", "Cajun Delights", "John Doe", "-", "-", "Norway", "-"],
                ["1", "Exotic Liquids", "John Doe", "-", "-", "Norway", "-"],
                ["3", "Mayumi's", "John Doe", "-", "-", "Norway", "-"],
            ],
            "/categories/": [
                ["ID", "Category", "Description"],
                ["1", "Beverages", "-"],
                ["2", "Condiments", "-"],
                ["3", "Produce", "-"],
            ],
            "/shippers/": [
                ["ID", "Company", "Phone"],
                ["1", "Speedy Express", "123-456"],
                ["2", "United Package", "123-456"],
            ],
        }
        for address, table in tables.items():
            with self.subTest(address=address):
                self.assertEqual(read_table(self.client.get(address)), table)

    def test_a_name_in_a_list_leads_to_its_own_page(self):
        pages = {
            "/products/": {"/products/2/", "/suppliers/1/", "/categories/2/"},
            "/suppliers/": {"/suppliers/2/"},
            "/categories/": {"/categories/1/"},
        }
        for address, links in pages.items():
            with self.subTest(address=address):
                self.assertLessEqual(links, set(read_links(self.client.get(address))))

    def test_a_category_lists_its_products(self):
        rows = read_table(self.client.get("/categories/2/"))
        self.assertEqual([row[1] for row in rows], ["Name", "Aniseed Syrup", "Gumbo Mix"])
        self.assertNotIn("Category", rows[0])

    def test_a_supplier_lists_its_products(self):
        rows = read_table(self.client.get("/suppliers/1/"))
        self.assertEqual([row[1] for row in rows], ["Name", "Aniseed Syrup", "Chai"])
        self.assertNotIn("Supplier", rows[0])

    def test_sales_and_purchases_are_only_for_the_office(self):
        viewers = {
            "visitor": (None, False),
            "customer": (create_user("customer", roles=()), False),
            "office": (create_user("office"), True),
        }
        for address, section in (("/products/1/", "Stock history"), ("/suppliers/1/", "Purchases")):
            for name, (user, may_see) in viewers.items():
                with self.subTest(address=address, viewer=name):
                    self.client.logout()
                    if user:
                        self.client.force_login(user)
                    page = read_text(self.client.get(address))
                    self.assertEqual("Revenue" in page, may_see)
                    self.assertEqual(section in page, may_see)

    def test_a_visitor_sees_whether_a_product_can_be_bought(self):
        for product_id, label in ((1, "Chai In stock"), (4, "Tofu Discontinued")):
            with self.subTest(label=label):
                self.assertIn(label, read_text(self.client.get(f"/products/{product_id}/")))
        gone = create_product(product_name="Espresso", units_in_stock=0)
        self.assertIn("Espresso Sold out", read_text(self.client.get(f"/products/{gone.pk}/")))

    def test_a_visitor_comes_back_to_the_product_after_signing_in(self):
        self.assertIn("/login/?next=/products/1/", read_links(self.client.get("/products/1/")))

    def test_pages_that_do_not_exist(self):
        for address in ("/products/99/", "/suppliers/99/", "/categories/99/"):
            with self.subTest(address=address):
                self.assertEqual(self.client.get(address).status_code, 404)


class ProductPageTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)

    def test_the_office_sees_what_was_sold_and_to_whom(self):
        response = self.client.get("/products/3/")
        self.assertEqual(
            [(figure.label, figure.value) for figure in response.context["figures"]],
            [("Revenue", "$82.20"), ("Orders", "2"), ("Units sold", "4")],
        )
        self.assertEqual(
            read_table(response),
            [
                ["Order", "Date", "Customer", "Quantity", "Unit price", "Amount"],
                ["4", "1998-03-02", "Berglunds", "1", "$21.35", "$21.35"],
                ["2", "1997-03-05", "Berglunds", "3", "$21.35", "$60.85"],
            ],
        )

    def test_a_product_nobody_ordered(self):
        self.assertContains(self.client.get("/products/4/"), "Nobody has ordered this product yet.")

    def test_a_product_with_nothing_filled_in(self):
        product = create_product(
            unit_price=None, units_in_stock=None, units_on_order=None, reorder_level=None,
            supplier=None, category=None,
        )
        response = self.client.get(f"/products/{product.pk}/")
        self.assertContains(response, "Test Product")
        self.assertNotContains(response, "None")


class SupplierPageTest(TestCase):
    def test_only_a_homepage_with_a_web_address_is_a_link(self):
        web = create_supplier(homepage="Mayumi's (on the web)#http://example.com/mayumi.htm#")
        file = create_supplier(homepage="#CAJUN.HTM#")

        response = self.client.get(f"/suppliers/{web.pk}/")
        self.assertIn("http://example.com/mayumi.htm", read_links(response))
        self.assertContains(response, "Mayumi&#x27;s (on the web)</a>")

        response = self.client.get(f"/suppliers/{file.pk}/")
        self.assertContains(response, "CAJUN.HTM")
        self.assertFalse([link for link in read_links(response) if "CAJUN" in link])


class ShippersTest(TestCase):
    def test_a_shipper_without_a_phone_number(self):
        create_shipper(phone=None)
        self.assertNotContains(self.client.get("/shippers/"), "None")
