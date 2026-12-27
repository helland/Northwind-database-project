"""Tests for how long the stock lasts and what to buy more of."""

from __future__ import annotations

from datetime import date, timedelta

from django.http import HttpResponse
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from main.models import Product
from main.services.sales import units_sold
from main.tests.factories import (
    create_line,
    create_order,
    create_product,
    create_supplier,
    create_user,
)

from ..models import StockStatus
from ..services.inventory import StockLevel, get_levels


class StockLevelTest(SimpleTestCase):
    """90 units sold in 90 days is one per day, so 30 units last 30 days."""

    def _level(
        self, in_stock: int | None, on_order: int | None, reorder_level: int | None, sold: int,
        discontinued: int = 0,
    ) -> StockLevel:
        return StockLevel(
            Product(
                units_in_stock=in_stock,
                units_on_order=on_order,
                reorder_level=reorder_level,
                discontinued=discontinued,
            ),
            sold,
        )

    def test_the_status_counts_what_is_already_on_its_way(self):
        cases = [
            # in stock, on order, reorder level, sold in 90 days
            ((11, 0, 10, 0), StockStatus.IN_STOCK),
            ((10, 0, 10, 0), StockStatus.REORDER),
            ((10, 1, 10, 0), StockStatus.ON_ORDER),
            ((2, 8, 10, 0), StockStatus.REORDER),
            ((0, 0, 0, 0), StockStatus.REORDER),
            ((None, None, None, 0), StockStatus.REORDER),
            ((30, 0, 0, 90), StockStatus.IN_STOCK),
            ((29, 0, 0, 90), StockStatus.REORDER),
            ((29, 1, 0, 90), StockStatus.ON_ORDER),
        ]
        for numbers, status in cases:
            with self.subTest(numbers=numbers):
                self.assertEqual(self._level(*numbers).status, status)

    def test_a_discontinued_product_is_never_bought(self):
        level = self._level(0, 0, 10, 90, discontinued=1)
        self.assertEqual((level.status, level.to_buy), (StockStatus.DISCONTINUED, 0))

    def test_the_days_left_depend_on_how_fast_a_product_sells(self):
        cases = [((39, 0, 10, 20), 175), ((39, 100, 10, 20), 175), ((0, 0, 0, 5), 0), ((39, 0, 10, 0), None)]
        for numbers, days in cases:
            with self.subTest(numbers=numbers):
                self.assertEqual(self._level(*numbers).days_left, days)

    def test_a_purchase_lasts_60_days_or_doubles_the_reorder_level_in_tens(self):
        cases = [
            # in stock, on order, reorder level, sold in 90 days
            ((29, 0, 0, 90), 40),
            ((10, 12, 25, 90), 40),
            ((5, 0, 5, 1), 10),
            ((0, 0, 0, 0), 10),
            ((0, 0, 10, 30), 20),
            ((0, 0, 10, 31), 30),
            ((30, 0, 0, 90), 0),
        ]
        for numbers, units in cases:
            with self.subTest(numbers=numbers):
                self.assertEqual(self._level(*numbers).to_buy, units)


class UnitsSoldTest(TestCase):
    def _sell(self, product: Product, units: int, day: date) -> None:
        create_line(create_order(order_date=day), product, quantity=units)

    def test_only_the_last_days_count(self):
        chai, syrup = create_product(), create_product()
        today = date(1997, 6, 30)
        self._sell(chai, 1, today)
        self._sell(chai, 2, today - timedelta(days=89))
        self._sell(chai, 4, today - timedelta(days=90))
        self._sell(chai, 8, today + timedelta(days=1))
        self._sell(syrup, 16, today)
        self.assertEqual(units_sold(90, until=today), {chai.pk: 3, syrup.pk: 16})

    def test_years_without_orders_are_skipped(self):
        chai = create_product()
        self._sell(chai, 1, date(1998, 1, 1))
        self._sell(chai, 2, date(1998, 5, 6))
        # One day for today and nine from before the pause
        self.assertEqual(units_sold(10, until=date(2026, 12, 26)), {chai.pk: 2})
        self._sell(chai, 4, date(2026, 12, 26))
        self.assertEqual(units_sold(10, until=date(2026, 12, 26)), {chai.pk: 6})
        self.assertEqual(units_sold(127, until=date(2026, 12, 26)), {chai.pk: 7})

    def test_the_levels_of_an_earlier_day(self):
        chai = create_product()
        self._sell(chai, 1, date(1997, 6, 30))
        self._sell(chai, 2, date(1997, 7, 1))
        (level,) = get_levels(on=date(1997, 6, 30))
        self.assertEqual(level.sold, 1)

    def test_nothing_was_ever_sold(self):
        self.assertEqual(units_sold(90, until=timezone.localdate()), {})


class WhatToBuyTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)

    @staticmethod
    def _to_buy(response: HttpResponse) -> dict[str, list[tuple[str, int]]]:
        return {
            str(supplier): [(level.product.product_name, level.to_buy) for level in levels]
            for supplier, levels in response.context["purchases"].items()
        }

    def test_products_that_run_low_are_listed_by_supplier(self):
        exotic, cajun = create_supplier(company_name="Exotic"), create_supplier(company_name="Cajun")
        low = {"units_in_stock": 0, "units_on_order": 0, "reorder_level": 5}
        create_product(product_name="Chai", supplier=exotic, **low)
        create_product(product_name="Syrup", supplier=exotic, **low)
        create_product(product_name="Gumbo", supplier=cajun, **low)
        create_product(product_name="Loose", supplier=None, **low)
        create_product(product_name="Plenty", supplier=cajun)
        self.assertEqual(
            self._to_buy(self.client.get("/purchases/what-to-buy/")),
            {"Exotic": [("Chai", 10), ("Syrup", 10)], "Cajun": [("Gumbo", 10)], "None": [("Loose", 10)]},
        )

    def test_the_front_page_counts_them(self):
        create_product(units_in_stock=0, units_on_order=0)
        create_product()
        figures = {figure.label: figure.value for figure in self.client.get("/").context["figures"]}
        self.assertEqual(figures["Products to buy"], "1")

    def test_nothing_to_buy(self):
        create_product()
        response = self.client.get("/purchases/what-to-buy/")
        self.assertContains(response, "Every product has enough in stock or on order.")
