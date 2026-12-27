"""Tests for the search."""

from __future__ import annotations

from django.test import TestCase

from .factories import (
    create_customer,
    create_employee,
    create_order,
    create_product,
    create_supplier,
    create_user,
)
from .page_reader import read_links, read_text


class SearchTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        supplier = create_supplier(
            company_name="Aux joyeux ecclésiastiques", contact_name="Guylène Nodier",
            city="Paris", country="France",
        )
        create_product(product_name="Côte de Blaye", supplier=supplier)
        create_product(product_name="Rød Kaviar", supplier=supplier)
        create_customer(
            customer_id="PARIS", company_name="Paris spécialités", contact_name="Marie Bertrand",
            city="Paris", country="France",
        )
        create_employee(first_name="Nancy", last_name="Davolio", title="Sales Representative")
        create_order(order_id=10248)
        cls.user = create_user()

    def _search(self, text: str) -> dict[str, list[str]]:
        response = self.client.get("/search/", {"q": text})
        self.assertEqual(response.status_code, 200)
        return {kind.title: [str(hit) for hit in kind.hits] for kind in response.context["found"]}

    def test_accents_and_capitals_do_not_matter(self):
        self.assertEqual(self._search("COTE"), {"Products": ["Côte de Blaye"]})
        self.assertEqual(self._search("rod kaviar"), {"Products": ["Rød Kaviar"]})
        self.assertEqual(self._search("Rød"), {"Products": ["Rød Kaviar"]})

    def test_every_word_has_to_match_but_not_in_the_same_field(self):
        self.assertEqual(self._search("guylene france"), {"Suppliers": ["Aux joyeux ecclésiastiques"]})
        self.assertEqual(self._search("guylene germany"), {})

    def test_customers_employees_and_orders_are_only_for_the_office(self):
        for user in (None, create_user("customer", roles=())):
            if user:
                self.client.force_login(user)
            for text in ("Bertrand", "Nancy", "10248"):
                with self.subTest(user=user, text=text):
                    self.assertEqual(self._search(text), {})
            self.assertEqual(self._search("Paris"), {"Suppliers": ["Aux joyeux ecclésiastiques"]})

        self.client.force_login(self.user)
        self.assertEqual(self._search("Bertrand"), {"Customers": ["Paris spécialités"]})
        self.assertEqual(self._search("Nancy"), {"Employees": ["Mr. Nancy Davolio"]})
        self.assertEqual(
            self._search("Paris"),
            {"Suppliers": ["Aux joyeux ecclésiastiques"], "Customers": ["Paris spécialités"]},
        )

    def test_an_order_is_found_by_its_number(self):
        self.client.force_login(self.user)
        for text in ("10248", " #10248 "):
            with self.subTest(text=text):
                self.assertEqual(self._search(text), {"Orders": ["Order #10248"]})
        for text in ("1024", "²", "99999", "9" * 5000):
            with self.subTest(text=text[:10]):
                self.assertEqual(self._search(text), {})

    def test_a_hit_shows_the_place_it_is_in(self):
        create_supplier(company_name="Nowhere Foods", city=None, country="Norway")
        page = read_text(self.client.get("/search/", {"q": "aux"}))
        self.assertIn("Aux joyeux ecclésiastiques Paris, France", page)
        page = read_text(self.client.get("/search/", {"q": "nowhere"}))
        self.assertIn("Nowhere Foods Norway", page)

    def test_a_visitor_comes_back_to_the_search_after_signing_in(self):
        response = self.client.get("/search/", {"q": "marie bertrand"})
        self.assertIn("/login/?next=/search/%3Fq%3Dmarie%2Bbertrand", read_links(response))

    def test_a_search_without_text_or_hits(self):
        self.assertEqual(self._search("  "), {})
        self.assertNotContains(self.client.get("/search/"), "Nothing matches")
        response = self.client.get("/search/", {"q": "<b>zzz</b>"})
        self.assertContains(response, 'Nothing matches "&lt;b&gt;zzz&lt;/b&gt;"')
        self.assertIn(
            "Staff can sign in to search customers, employees and orders too.", read_text(response)
        )
