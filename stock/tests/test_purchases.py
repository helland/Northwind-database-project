"""Tests for buying from suppliers: placing a purchase, receiving its goods and cancelling it."""

from __future__ import annotations

from datetime import date, timedelta

from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone

from main.models import Origin, Product
from main.tests.factories import create_product, create_supplier, create_user
from main.tests.page_reader import (
    read_fields,
    read_messages,
    read_table,
    read_tables,
    read_text,
)

from ..models import Purchase, StockMovement
from ..services import purchases
from .factories import create_purchase


class PurchaseTestCase(TestCase):
    """Two products of one supplier, with 39 and 13 units in stock, seen by someone with every role."""

    @classmethod
    def setUpTestData(cls):
        cls.buyer = create_user("buyer", roles=("Purchasing", "Warehouse"))
        cls.supplier = create_supplier(company_name="Exotic Liquids")
        cls.chai = create_product(
            product_name="Chai", units_in_stock=39, units_on_order=0, reorder_level=10
        )
        cls.syrup = create_product(
            product_name="Syrup", units_in_stock=13, units_on_order=0, reorder_level=25
        )

    def setUp(self):
        self.client.force_login(self.buyer)

    def assert_units(self, product: Product, *, in_stock: int, on_order: int) -> None:
        product.refresh_from_db()
        self.assertEqual((product.units_in_stock, product.units_on_order), (in_stock, on_order))


class PurchaseListTest(PurchaseTestCase):
    def test_the_list_filters_and_counts(self):
        today = timezone.localdate()
        late = create_purchase({self.chai: 10}, on=date(2026, 1, 5), expected_on=date(2026, 1, 19))
        coming = create_purchase({self.chai: 20, self.syrup: 30}, on=date(2026, 2, 2), expected_on=today)
        complete = create_purchase({self.syrup: 5}, on=date(2026, 3, 2), expected_on=date(2026, 3, 16))
        purchases.receive_goods(complete.pk, {self.syrup.pk: 5})
        rows = {
            late.pk: [str(late.pk), "2026-01-05", "Exotic Liquids", "2026-01-19", "10", "0", "Overdue"],
            coming.pk: [str(coming.pk), "2026-02-02", "Exotic Liquids", f"{today}", "50", "0", "On its way"],
            complete.pk: [str(complete.pk), "2026-03-02", "Exotic Liquids", "2026-03-16", "5", "5", "Received"],
        }
        header = ["Purchase", "Ordered", "Supplier", "Expected", "Units", "Received", "Status"]
        lists = {
            "": [complete, coming, late],
            "open": [coming, late],
            "overdue": [late],
        }
        for status, shown in lists.items():
            with self.subTest(status=status):
                response = self.client.get("/purchases/", {"status": status})
                self.assertEqual(
                    read_table(response), [header, *(rows[purchase.pk] for purchase in shown)]
                )
                self.assertIn("All (3) On their way (2) Overdue (1)", read_text(response))

    def test_the_page_of_a_supplier_only_lists_its_own_purchases(self):
        create_purchase({create_product(supplier=create_supplier()): 5})
        purchase = create_purchase({self.chai: 10})
        _, bought = read_tables(self.client.get(f"/suppliers/{self.supplier.pk}/"))
        self.assertEqual([row[0] for row in bought], ["Purchase", str(purchase.pk)])


class NewPurchaseTest(PurchaseTestCase):
    def _place(self, chai: object = "", syrup: object = "", **values: object) -> HttpResponse:
        data = {
            "expected_on": timezone.localdate() + timedelta(days=10),
            f"units-{self.chai.pk}": chai,
            f"units-{self.syrup.pk}": syrup,
        }
        address = f"/purchases/new/{self.supplier.pk}/"
        return self.client.post(address, data | values, follow=True)

    def test_the_form_suggests_what_is_running_low(self):
        create_product(product_name="Gone", units_in_stock=0, discontinued=1)
        create_product(product_name="Tofu", supplier=create_supplier(), units_in_stock=0)
        response = self.client.get(f"/purchases/new/{self.supplier.pk}/")
        form = response.context["form"]
        self.assertEqual(
            [(level.product.product_name, field.value()) for level, field in form.rows()],
            [("Chai", None), ("Syrup", 40)],
        )
        self.assertEqual(form["expected_on"].value(), timezone.localdate() + timedelta(weeks=2))

    def test_a_purchase_puts_its_units_on_order(self):
        response = self._place(chai=20)
        purchase = Purchase.objects.get()
        self.assertRedirects(response, f"/purchases/{purchase.pk}/")
        self.assertEqual(read_messages(response), [f"Purchase {purchase.pk} is placed."])
        self.assertEqual(
            (purchase.supplier, purchase.origin, purchase.placed_by, purchase.ordered_on, purchase.expected_on),
            (
                self.supplier, Origin.STAFF, self.buyer, timezone.localdate(),
                timezone.localdate() + timedelta(days=10),
            ),
        )
        self.assertEqual(
            read_table(response),
            [
                ["Product", "Package", "Ordered", "Received", "Came in now"],
                ["Chai", "-", "20", "0", ""],
            ],
        )
        self.assert_units(self.chai, in_stock=39, on_order=20)
        self.assert_units(self.syrup, in_stock=13, on_order=0)

    def test_a_purchase_can_come_in_today(self):
        self._place(chai=1, expected_on=timezone.localdate())
        self.assertEqual(Purchase.objects.get().expected_on, timezone.localdate())

    def test_a_mistake_is_explained_and_nothing_is_ordered(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        Product.objects.filter(pk=self.syrup.pk).update(units_on_order=100)
        mistakes = [
            ({}, "Fill in how many units to buy."),
            ({"chai": 0, "syrup": 0}, "Fill in how many units to buy."),
            ({"chai": -1}, "Ensure this value is greater than or equal to 0."),
            ({"chai": 40_000}, "Ensure this value is less than or equal to 32767."),
            ({"syrup": 32_700}, "Ensure this value is less than or equal to 32667."),
            ({"chai": "ten"}, "Enter a whole number."),
            ({"chai": 1, "expected_on": yesterday}, "This date has already passed."),
        ]
        for values, explanation in mistakes:
            with self.subTest(values=values):
                self.assertContains(self._place(**values), explanation)
        self.assertEqual(Purchase.objects.count(), 0)

    def test_nothing_can_be_bought_from_a_supplier_without_products_for_sale(self):
        create_product(supplier=(supplier := create_supplier()), discontinued=1)
        address = f"/purchases/new/{supplier.pk}/"
        for response in (
            self.client.get(address),
            self.client.post(address, {"expected_on": timezone.localdate()}),
        ):
            self.assertContains(response, "Northwind doesn't sell any products of this supplier.")
        self.assertFalse(Purchase.objects.exists())


class ReceiveGoodsTest(PurchaseTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.purchase = create_purchase({cls.chai: 20, cls.syrup: 30})

    def _receive(self, **units: int) -> HttpResponse:
        data = {f"units-{getattr(self, name).pk}": number for name, number in units.items()}
        return self.client.post(f"/purchases/{self.purchase.pk}/receive/", data, follow=True)

    def _ledger(self) -> list[tuple[object, ...]]:
        movements = StockMovement.objects.order_by("pk")
        return list(movements.values_list(
            "product__product_name", "reason", "quantity", "purchase_id", "moved_by", "moved_on"
        ))

    def test_everything_at_once_closes_the_purchase(self):
        response = self._receive(chai=20, syrup=30)
        self.assertRedirects(response, f"/purchases/{self.purchase.pk}/")
        self.assertEqual(read_messages(response), ["50 units are in stock."])
        self.assertIn("Received", read_text(response))
        self.assertNotIn("Came in now", read_text(response))
        self.assertNotIn("Cancel purchase", read_text(response))
        self.assert_units(self.chai, in_stock=59, on_order=0)
        self.assert_units(self.syrup, in_stock=43, on_order=0)
        self.purchase.refresh_from_db()
        self.assertEqual(self.purchase.closed_on, timezone.localdate())
        today = timezone.localdate()
        self.assertEqual(
            self._ledger(),
            [
                ("Chai", "received", 20, self.purchase.pk, self.buyer.pk, today),
                ("Syrup", "received", 30, self.purchase.pk, self.buyer.pk, today),
            ],
        )

    def test_a_part_keeps_the_purchase_open_for_the_rest(self):
        response = self._receive(chai=5)
        self.assertEqual(
            read_table(response)[1:], [["Chai", "-", "20", "5", ""], ["Syrup", "-", "30", "0", ""]]
        )
        still_to_come = {f"units-{self.chai.pk}": "15", f"units-{self.syrup.pk}": "30"}
        self.assertLessEqual(still_to_come.items(), read_fields(response).items())
        self.assert_units(self.chai, in_stock=44, on_order=15)
        self.assert_units(self.syrup, in_stock=13, on_order=30)

        self._receive(chai=15)
        self.assert_units(self.chai, in_stock=59, on_order=0)
        self.purchase.refresh_from_db()
        self.assertIsNone(self.purchase.closed_on)

        self._receive(syrup=30)
        self.purchase.refresh_from_db()
        self.assertEqual(self.purchase.closed_on, timezone.localdate())

    def test_a_mistake_is_explained_and_nothing_comes_in(self):
        mistakes = [
            ({}, "Fill in how many units came in."),
            ({"chai": 21}, "Ensure this value is less than or equal to 20."),
        ]
        for units, explanation in mistakes:
            with self.subTest(units=units):
                self.assertContains(self._receive(**units), explanation)
        self.assertEqual(self._ledger(), [])

    def test_the_same_goods_do_not_come_in_twice(self):
        self._receive(chai=20, syrup=30)
        response = self._receive(chai=20, syrup=30)
        self.assertEqual(
            read_messages(response),
            ["Someone else changed this purchase just now. Nothing was received."],
        )
        self.assert_units(self.chai, in_stock=59, on_order=0)
        with self.assertRaises(purchases.PurchaseNotOpen):
            purchases.receive_goods(self.purchase.pk, {self.chai.pk: 1})

    def test_more_than_is_still_to_come_is_refused(self):
        purchases.receive_goods(self.purchase.pk, {self.chai.pk: 15})
        with self.assertRaises(purchases.MoreThanOrdered) as refused:
            purchases.receive_goods(self.purchase.pk, {self.chai.pk: 6})
        self.assertEqual(refused.exception.outstanding, {self.chai.pk: 5})
        self.assert_units(self.chai, in_stock=54, on_order=5)

    def test_the_stock_never_grows_past_what_its_column_holds(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=32_760)
        self.assertEqual(
            read_messages(self._receive(chai=8)),
            ["The stock of a product can't go over 32,767 units."],
        )
        self.assert_units(self.chai, in_stock=32_760, on_order=20)
        self._receive(chai=7)
        self.assert_units(self.chai, in_stock=32_767, on_order=13)

    def test_cancelling_stops_waiting_for_the_rest(self):
        self._receive(chai=5)
        response = self.client.post(f"/purchases/{self.purchase.pk}/cancel/", follow=True)
        self.assertEqual(read_messages(response), [f"Purchase {self.purchase.pk} is cancelled."])
        self.assertIn("Cancelled", read_text(response))
        self.assert_units(self.chai, in_stock=44, on_order=0)
        self.assert_units(self.syrup, in_stock=13, on_order=0)

        response = self.client.post(f"/purchases/{self.purchase.pk}/cancel/", follow=True)
        self.assertEqual(read_messages(response), [f"Purchase {self.purchase.pk} can't be cancelled."])


class PurchaseRolesTest(PurchaseTestCase):
    """Who may buy, receive and cancel."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.purchase = create_purchase({cls.chai: 20})

    def _answers(self) -> dict[str, int]:
        """The answer to each action, with nothing filled in or for a purchase that isn't there."""
        actions = {
            "buy": f"/purchases/new/{self.supplier.pk}/",
            "receive": f"/purchases/{self.purchase.pk}/receive/",
            "cancel": "/purchases/0/cancel/",
            "count": f"/products/{self.chai.pk}/stock/count/",
        }
        return {action: self.client.post(address).status_code for action, address in actions.items()}

    def test_each_role_may_only_do_its_own_part(self):
        roles = [
            (("Office",), {"buy": 403, "receive": 403, "cancel": 403, "count": 403}),
            (("Sales",), {"buy": 403, "receive": 403, "cancel": 403, "count": 403}),
            (("Purchasing",), {"buy": 200, "receive": 403, "cancel": 302, "count": 403}),
            (("Warehouse",), {"buy": 403, "receive": 200, "cancel": 403, "count": 200}),
        ]
        for role, answers in roles:
            with self.subTest(role=role):
                self.client.force_login(create_user(role[0], roles=role))
                self.assertEqual(self._answers(), answers)

    def test_the_pages_only_show_the_buttons_someone_can_use(self):
        buttons = {
            f"/purchases/{self.purchase.pk}/": {"Receive goods": "Warehouse", "Cancel purchase": "Purchasing"},
            f"/products/{self.chai.pk}/stock/": {"Save count": "Warehouse"},
            "/purchases/what-to-buy/": {"Order from this supplier": "Purchasing"},
            f"/suppliers/{self.supplier.pk}/": {"Order from this supplier": "Purchasing"},
        }
        for role in ("Office", "Sales", "Purchasing", "Warehouse"):
            self.client.force_login(create_user(role, roles=(role,)))
            for address, owners in buttons.items():
                page = read_text(self.client.get(address))
                with self.subTest(role=role, address=address):
                    self.assertEqual({button: button in page for button in owners}, {
                        button: owner == role for button, owner in owners.items()
                    })

    def test_a_link_can_not_change_anything(self):
        for action in ("receive", "cancel"):
            with self.subTest(action=action):
                response = self.client.get(f"/purchases/{self.purchase.pk}/{action}/")
                self.assertEqual(response.status_code, 405)
        response = self.client.get(f"/products/{self.chai.pk}/stock/count/")
        self.assertEqual(response.status_code, 405)
