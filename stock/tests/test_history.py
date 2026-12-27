"""Tests for the stock ledger and the page that shows it for one product."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone

from main.models import Order, Origin, Product
from main.services import orders
from main.services.orders import NewLine
from main.tests.factories import create_order, create_product, create_user
from main.tests.page_reader import read_links, read_messages, read_table, read_text

from ..models import MovementReason, StockMovement
from ..services import ledger, purchases
from .factories import create_purchase


class StockHistoryTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.keeper = create_user("keeper", roles=("Warehouse",))
        cls.chai = create_product(product_name="Chai", units_in_stock=39, units_on_order=0)

    def setUp(self):
        self.client.force_login(self.keeper)

    def _open(self) -> HttpResponse:
        return self.client.get(f"/products/{self.chai.pk}/stock/")

    def _count(self, units: object, note: str = "") -> HttpResponse:
        address = f"/products/{self.chai.pk}/stock/count/"
        return self.client.post(address, {"units": units, "note": note}, follow=True)

    def _sell(self, units: int) -> Order:
        example = Order.objects.first() or create_order()
        return orders.place_order(
            customer=example.customer,
            employee=example.employee,
            shipper=example.ship_via,
            required_date=timezone.localdate(),
            freight=Decimal(0),
            lines=[NewLine(self.chai.pk, units)],
            origin=Origin.STAFF,
            placed_by=self.keeper,
        )

    def test_every_change_shows_what_happened_and_the_stock_after_it(self):
        sold = self._sell(5)
        cancelled = self._sell(4)
        orders.cancel_order(cancelled.pk, cancelled_by=self.keeper)
        purchase = create_purchase({self.chai: 20})
        purchases.receive_goods(purchase.pk, {self.chai.pk: 15}, received_by=self.keeper)
        response = self._count(48, note="One is broken")

        today = f"{timezone.localdate()}"
        self.assertEqual(
            read_table(response),
            [
                ["Date", "What happened", "Note", "By", "Units", "In stock after it"],
                [today, "Stock count", "One is broken", "keeper", "-1", "48"],
                [today, f"Received, purchase {purchase.pk}", "-", "keeper", "+15", "49"],
                [today, f"Order cancelled, order {cancelled.pk}", "-", "keeper", "+4", "34"],
                [today, f"Sold, order {cancelled.pk}", "-", "keeper", "-4", "30"],
                [today, f"Sold, order {sold.pk}", "-", "keeper", "-5", "34"],
            ],
        )
        links = read_links(response)
        self.assertIn(f"/orders/{sold.pk}/", links)
        self.assertIn(purchase.get_absolute_url(), links)
        self.assertNotIn(f"/orders/{cancelled.pk}/", links)
        self.assertNotIn("", links)
        self.assertIn(f"Purchase {purchase.pk}, 5 units expected", read_text(response))

    def test_what_comes_in_first_is_at_the_top(self):
        today = timezone.localdate()
        later = create_purchase({self.chai: 10}, expected_on=today + timedelta(days=9))
        sooner = create_purchase({self.chai: 10}, expected_on=today + timedelta(days=2))
        complete = create_purchase({self.chai: 10}, expected_on=today)
        purchases.receive_goods(complete.pk, {self.chai.pk: 10})
        incoming = self._open().context["incoming"]
        self.assertEqual([line.purchase for line in incoming], [sooner, later])

    def test_a_product_nothing_happened_to(self):
        self.assertContains(self._open(), "Nothing has changed since this site started to keep track.")
        self.assertEqual(self.client.get("/products/99/stock/").status_code, 404)

    def test_the_chart_has_the_stock_at_the_end_of_each_day(self):
        today = timezone.localdate()
        for days_ago, units in ((89, 30), (2, -20), (0, -1), (0, 4)):
            ledger.move(
                {self.chai.pk: units}, reason=MovementReason.COUNTED, on=today - timedelta(days=days_ago)
            )
        chart = self._open().context["chart"]
        (series,) = chart["series"]
        self.assertEqual(len(series["values"]), 90)
        self.assertEqual(series["values"][:2], [69, 69])
        self.assertEqual(series["values"][-4:], [69, 49, 49, 52])
        self.assertEqual(chart["names"][-1], f"{today}")

    def test_a_count_sets_the_stock_and_tells_the_difference(self):
        answers = [
            (35, "The stock is changed by -4 units."),
            (1000, "The stock is changed by +965 units."),
            (1000, "The stock was right."),
        ]
        for units, answer in answers:
            with self.subTest(units=units):
                response = self._count(units)
                self.assertEqual(read_messages(response), [answer])
                self.chai.refresh_from_db()
                self.assertEqual(self.chai.units_in_stock, units)
        self.assertEqual(list(StockMovement.objects.values_list("quantity", flat=True)), [-4, 965])

    def test_a_count_with_a_mistake_changes_nothing(self):
        for units, explanation in (
            ("", "This field is required."),
            (-1, "Ensure this value is greater than or equal to 0."),
            (40_000, "Ensure this value is less than or equal to 32767."),
        ):
            with self.subTest(units=units):
                self.assertContains(self._count(units), explanation)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_an_unknown_stock_counts_as_empty(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=None)
        self._count(3)
        self.assertEqual(StockMovement.objects.get().quantity, 3)


class StockAdminTest(TestCase):
    def test_purchases_and_movements_can_only_be_looked_at(self):
        self.client.force_login(create_user("admin", is_staff=True, is_superuser=True))
        chai = create_product(product_name="Chai")
        purchase = create_purchase({chai: 20})
        purchases.receive_goods(purchase.pk, {chai.pk: 15})
        for row in (purchase, StockMovement.objects.get()):
            pages = f"/admin/stock/{row._meta.model_name}/"
            with self.subTest(pages=pages):
                self.assertContains(self.client.get(pages), "result_list")
                self.assertContains(self.client.get(f"{pages}{row.pk}/change/"), "Chai")
                self.assertEqual(self.client.get(f"{pages}add/").status_code, 403)
                self.assertEqual(self.client.post(f"{pages}{row.pk}/change/").status_code, 403)
                self.assertEqual(self.client.post(f"{pages}{row.pk}/delete/").status_code, 403)
