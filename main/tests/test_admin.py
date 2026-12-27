"""Tests for the admin. A model that doesn't fit its table fails here."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.apps import apps
from django.contrib import admin
from django.db.models import Model
from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse

from ..models import (
    CancelledOrder,
    Customer,
    CustomerDemographic,
    Order,
    PlacedOrder,
    Product,
    ProductList,
    ProductListEntry,
    Region,
    Shipper,
    Supplier,
    Territory,
    UsState,
)
from .factories import create_sales, create_shipper, create_user


class AdminTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.administrator = create_user("admin", is_staff=True, is_superuser=True)
        create_sales()
        region = Region.objects.create(region_id=1, region_description="Eastern")
        Territory.objects.create(territory_id="01581", territory_description="Westboro", region=region)
        UsState.objects.create(state_id=1, state_name="Alabama")
        CustomerDemographic.objects.create(customer_type_id="CORP")
        favourites = ProductList.objects.create(user=cls.administrator, name="Favourites")
        ProductListEntry.objects.create(product_list=favourites, product_id=1)
        PlacedOrder.objects.create(order_id=4, placed_by=cls.administrator)
        CancelledOrder.objects.create(order_id=5, value=0)

    def setUp(self):
        self.client.force_login(self.administrator)

    def _address(self, row: Model, page: str) -> str:
        return reverse(f"admin:main_{row._meta.model_name}_{page}", args=[row.pk])

    def _save(self, row: Model, **changes: object) -> HttpResponse:
        """Open the page of a row, change some of its fields and press save."""
        address = self._address(row, "change")
        fields = self.client.get(address).context["adminform"].form.initial
        filled_in = {name: value for name, value in fields.items() if value is not None}
        return self.client.post(address, filled_in | changes)

    def test_every_list_and_every_row_opens(self):
        models = [model for model in apps.get_app_config("main").get_models() if admin.site.is_registered(model)]
        self.assertEqual(len(models), 15)
        for model in models:
            with self.subTest(model=model.__name__):
                rows = reverse(f"admin:main_{model._meta.model_name}_changelist")
                self.assertContains(self.client.get(rows), "result_list")
                page = self.client.get(self._address(model.objects.first(), "change"))
                self.assertEqual(page.status_code, 200)

    def test_searching_every_list_that_has_a_search_field(self):
        for model in (Supplier, Product, Customer, Order, ProductList):
            with self.subTest(model=model.__name__):
                rows = reverse(f"admin:main_{model._meta.model_name}_changelist")
                self.assertEqual(self.client.get(rows, {"q": "1"}).status_code, 200)

    def test_a_changed_row_is_saved(self):
        chai = Product.objects.get(pk=1)
        self.assertRedirects(
            self._save(chai, unit_price="19.95"), reverse("admin:main_product_changelist")
        )
        chai.refresh_from_db()
        self.assertEqual((chai.unit_price, chai.product_name), (Decimal("19.95"), "Chai"))

    def test_only_a_new_product_gets_its_stock_here(self):
        chai = Product.objects.get(pk=1)
        self._save(chai, units_in_stock=1000, units_on_order=1000)
        chai.refresh_from_db()
        self.assertEqual((chai.units_in_stock, chai.units_on_order), (39, 0))
        self.client.post(
            reverse("admin:main_product_add"),
            {"product_id": 5, "product_name": "Coffee", "discontinued": 0, "units_in_stock": 8},
        )
        self.assertEqual(Product.objects.get(pk=5).units_in_stock, 8)

    def test_a_product_can_not_have_less_than_nothing(self):
        response = self.client.post(
            reverse("admin:main_product_add"),
            {
                "product_id": 5, "product_name": "Coffee", "discontinued": 0,
                "units_in_stock": -1, "reorder_level": -1,
            },
        )
        errors = response.context["adminform"].form.errors
        self.assertEqual(set(errors), {"units_in_stock", "reorder_level"})
        self.assertFalse(Product.objects.filter(pk=5).exists())

    def test_an_order_can_not_be_added_here_because_its_products_can_not(self):
        self.assertEqual(self.client.get(reverse("admin:main_order_add")).status_code, 403)

    def test_an_order_shows_its_lines_and_keeps_them(self):
        order = Order.objects.get(pk=1)
        self.assertContains(
            self.client.get(self._address(order, "change")),
            "<ul><li>10 x Chai, $144.00</li><li>3 x Aniseed Syrup, $24.61</li></ul>",
            html=True,
        )
        self._save(order, required_date="1997-02-10")
        order.refresh_from_db()
        self.assertEqual(order.required_date, date(1997, 2, 10))
        self.assertEqual(order.details.count(), 2)

    def test_a_row_is_added(self):
        response = self.client.post(
            reverse("admin:main_shipper_add"),
            {"shipper_id": 7, "company_name": "Test Express", "phone": "123"},
        )
        self.assertRedirects(response, reverse("admin:main_shipper_changelist"))
        self.assertEqual(Shipper.objects.get(pk=7).company_name, "Test Express")

    def test_only_a_row_that_nothing_needs_can_be_deleted(self):
        needed = [
            Customer.objects.get(pk="ALFKI"),
            Shipper.objects.get(pk=1),
            Product.objects.get(pk=1),
            Order.objects.get(pk=1),
        ]
        for row in needed:
            with self.subTest(row=row):
                response = self.client.post(self._address(row, "delete"), {"post": "yes"})
                self.assertContains(response, "would require deleting the following protected")
                self.assertTrue(type(row).objects.filter(pk=row.pk).exists())

        unused = create_shipper()
        self.client.post(self._address(unused, "delete"), {"post": "yes"})
        self.assertFalse(Shipper.objects.filter(pk=unused.pk).exists())

    def test_a_placed_order_can_only_be_looked_at(self):
        placement = PlacedOrder.objects.get()
        self.assertEqual(self.client.get(reverse("admin:main_placedorder_add")).status_code, 403)
        self.assertEqual(self.client.post(self._address(placement, "change")).status_code, 403)
        self.assertEqual(self.client.post(self._address(placement, "delete")).status_code, 403)
