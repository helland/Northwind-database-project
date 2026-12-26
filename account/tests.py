"""Tests for the product lists."""

from __future__ import annotations

from decimal import Decimal

from django.http import HttpResponse
from django.test import TestCase

from main.models import ProductList, ProductListEntry
from main.tests.factories import create_product, create_user
from main.tests.page_reader import read_table


def _messages(response: HttpResponse) -> list[str]:
    return [str(message) for message in response.context["messages"]]


class ProductListTestCase(TestCase):
    """Signed in, with a list of 2 Chai and 1 Syrup. Someone else has a list with 1 Chai."""

    @classmethod
    def setUpTestData(cls):
        cls.user = create_user()
        cls.chai = create_product(product_name="Chai", unit_price=Decimal("18.00"), units_in_stock=39)
        cls.syrup = create_product(product_name="Syrup", unit_price=Decimal("10.05"), units_in_stock=13)
        cls.tofu = create_product(product_name="Tofu", unit_price=None, units_in_stock=0)
        cls.breakfast = ProductList.objects.create(user=cls.user, name="Breakfast")
        ProductListEntry.objects.create(product_list=cls.breakfast, product=cls.chai, quantity=2)
        ProductListEntry.objects.create(product_list=cls.breakfast, product=cls.syrup)
        cls.other_list = ProductList.objects.create(user=create_user("other"), name="Secret")
        ProductListEntry.objects.create(product_list=cls.other_list, product=cls.chai)
        cls.address = f"/account/product-lists/list-details/{cls.breakfast.pk}/"

    def setUp(self):
        self.client.force_login(self.user)

    def assert_quantities(self, product_list: ProductList, **quantities: int) -> None:
        entries = product_list.entries.values_list("product__product_name", "quantity")
        self.assertEqual(dict(entries), quantities)


class OverviewTest(ProductListTestCase):
    def test_it_only_has_your_own_lists_with_their_totals(self):
        ProductList.objects.create(user=self.user, name="Empty")
        rows = read_table(self.client.get("/account/product-lists/"))
        self.assertEqual(rows[0], ["Name", "Created", "Products", "Total"])
        self.assertEqual(
            [[name, products, total] for name, _, products, total in rows[1:]],
            [["Empty", "0", "$0.00"], ["Breakfast", "2", "$46.05"]],
        )

    def test_somebody_without_lists(self):
        self.client.force_login(create_user("newcomer"))
        response = self.client.get("/account/product-lists/")
        self.assertContains(response, "You have no product lists yet.")

    def test_a_new_list_opens_right_away(self):
        response = self.client.post("/account/product-lists/", {"name": "Party"}, follow=True)
        party = ProductList.objects.get(name="Party")
        self.assertRedirects(response, f"/account/product-lists/list-details/{party.pk}/")
        self.assertEqual(party.user, self.user)
        self.assertContains(response, "There are no products in this list yet.")

    def test_a_list_without_a_name_is_called_after_the_date(self):
        self.client.post("/account/product-lists/", {"name": ""})
        self.assertRegex(self.user.product_lists.first().name, r"^product-list-\d{4}-\d\d-\d\d-\d{4}$")

    def test_a_name_that_is_too_long(self):
        response = self.client.post("/account/product-lists/", {"name": "x" * 256})
        self.assertContains(response, "Ensure this value has at most 255 characters")
        self.assertEqual(self.user.product_lists.count(), 1)


class ListPageTest(ProductListTestCase):
    def test_the_products_with_their_amounts_and_the_total(self):
        rows = read_table(self.client.get(self.address))
        self.assertEqual(
            rows,
            [
                ["Product", "Supplier", "Category", "In stock", "Price", "Quantity", "Amount", "Remove"],
                ["Chai", "Test Supplier", "Beverages", "39", "$18.00", "", "$36.00", ""],
                ["Syrup", "Test Supplier", "Beverages", "13", "$10.05", "", "$10.05", ""],
                ["", "Total", "$46.05", ""],
            ],
        )

    def test_new_quantities_are_saved(self):
        response = self.client.post(
            self.address, {f"quantity-{self.chai.pk}": 5, f"quantity-{self.syrup.pk}": 3}, follow=True
        )
        self.assertRedirects(response, self.address)
        self.assertEqual(_messages(response), ["The list is saved."])
        self.assert_quantities(self.breakfast, Chai=5, Syrup=3)

    def test_a_wrong_quantity_is_explained_and_nothing_is_saved(self):
        mistakes = [
            ("0", "Ensure this value is greater than or equal to 1."),
            ("10000", "Ensure this value is less than or equal to 9999."),
            ("", "This field is required."),
            ("many", "Enter a whole number."),
        ]
        for quantity, explanation in mistakes:
            with self.subTest(quantity=quantity):
                response = self.client.post(
                    self.address, {f"quantity-{self.chai.pk}": quantity, f"quantity-{self.syrup.pk}": 3}
                )
                self.assertContains(response, explanation)
        self.assert_quantities(self.breakfast, Chai=2, Syrup=1)

    def test_a_product_that_was_added_in_another_tab_keeps_its_quantity(self):
        self.client.post(self.address, {f"quantity-{self.chai.pk}": 5})
        self.assert_quantities(self.breakfast, Chai=5, Syrup=1)

    def test_removing_a_product_keeps_quantities_that_were_not_saved_yet(self):
        self.client.post(
            self.address,
            {f"quantity-{self.chai.pk}": 2, f"quantity-{self.syrup.pk}": 7, "remove": self.chai.pk},
        )
        self.assert_quantities(self.breakfast, Syrup=7)
        self.assert_quantities(self.other_list, Chai=1)

    def test_a_product_that_is_added_twice_is_there_once_with_both_quantities(self):
        for quantity in (4, 3):
            response = self.client.post(
                f"{self.address}add/", {"product": self.tofu.pk, "quantity": quantity}, follow=True
            )
            self.assertEqual(_messages(response), ["Tofu is in the list."])
        self.assert_quantities(self.breakfast, Chai=2, Syrup=1, Tofu=7)

    def test_adding_more_stops_at_the_highest_quantity(self):
        for quantity in (9_000, 9_000):
            self.client.post(f"{self.address}add/", {"product": self.tofu.pk, "quantity": quantity})
        self.assert_quantities(self.breakfast, Chai=2, Syrup=1, Tofu=9_999)

    def test_adding_nothing_is_explained(self):
        response = self.client.post(f"{self.address}add/", {"product": "", "quantity": 1})
        self.assertContains(response, "This field is required.")
        self.assert_quantities(self.breakfast, Chai=2, Syrup=1)

    def test_another_name(self):
        response = self.client.post(f"{self.address}rename/", {"name": "Brunch"}, follow=True)
        self.assertContains(response, "<title>Brunch - Northwind</title>")
        response = self.client.post(f"{self.address}rename/", {"name": ""})
        self.assertContains(response, "This field is required.")
        self.assertContains(response, "<title>Brunch - Northwind</title>")
        self.breakfast.refresh_from_db()
        self.assertEqual(self.breakfast.name, "Brunch")

    def test_deleting_a_list(self):
        response = self.client.post(f"{self.address}delete/", follow=True)
        self.assertRedirects(response, "/account/product-lists/")
        self.assertEqual(_messages(response), ["The list Breakfast is deleted."])
        self.assertEqual(list(ProductList.objects.all()), [self.other_list])

    def test_a_link_can_not_change_a_list(self):
        for action in ("add", "rename", "delete"):
            with self.subTest(action=action):
                self.assertEqual(self.client.get(f"{self.address}{action}/").status_code, 405)


class OwnershipTest(ProductListTestCase):
    def test_nobody_can_see_or_change_the_list_of_someone_else(self):
        address = f"/account/product-lists/list-details/{self.other_list.pk}/"
        requests = {
            "": {"remove": self.chai.pk, f"quantity-{self.chai.pk}": 9},
            "add/": {"product": self.syrup.pk, "quantity": 1},
            "rename/": {"name": "Mine now"},
            "delete/": {},
        }
        self.assertEqual(self.client.get(address).status_code, 404)
        for action, data in requests.items():
            with self.subTest(action=action):
                self.assertEqual(self.client.post(address + action, data).status_code, 404)
        self.other_list.refresh_from_db()
        self.assertEqual(self.other_list.name, "Secret")
        self.assert_quantities(self.other_list, Chai=1)


class AddFromProductPageTest(ProductListTestCase):
    def _add(self, **data: object) -> HttpResponse:
        return self.client.post(f"/account/product-lists/add/{self.tofu.pk}/", data, follow=True)

    def test_to_one_of_your_lists(self):
        response = self._add(product_list=self.breakfast.pk, quantity=6)
        self.assertRedirects(response, f"/products/{self.tofu.pk}/")
        self.assertEqual(_messages(response), ["Tofu is in the list Breakfast."])
        self.assert_quantities(self.breakfast, Chai=2, Syrup=1, Tofu=6)

    def test_to_a_new_list(self):
        self._add(product_list="", quantity=6)
        self.assert_quantities(self.user.product_lists.first(), Tofu=6)
        self.assertEqual(self.user.product_lists.count(), 2)

    def test_not_to_the_list_of_someone_else(self):
        page = self.client.get(f"/products/{self.tofu.pk}/")
        self.assertContains(page, "Breakfast")
        self.assertNotContains(page, "Secret")
        for data in ({"product_list": self.other_list.pk, "quantity": 1}, {"quantity": 0}):
            with self.subTest(data=data):
                self.assertEqual(
                    _messages(self._add(**data)),
                    ["Choose one of your lists and a quantity from 1 to 9,999."],
                )
        self.assert_quantities(self.other_list, Chai=1)
        self.assertEqual(ProductList.objects.count(), 2)
