"""Tests for what the shippers charge per unit."""

from __future__ import annotations

from decimal import Decimal

from django.test import TestCase

from ..models import Product, Shipper
from ..services.freight import estimate_freight, get_freight_rates
from .factories import create_line, create_order, create_sales, create_shipper


class FreightTest(TestCase):
    """Speedy Express charged 30.75 for 41 units, and United Package 5.00 for 3 units."""

    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.speedy, cls.united = Shipper.objects.order_by("pk")

    def test_the_rate_is_the_average_over_the_orders_with_a_freight(self):
        unknown = create_order(ship_via=self.speedy, freight=None)
        create_line(unknown, Product.objects.first(), quantity=1_000)
        self.assertEqual(
            get_freight_rates(),
            {self.speedy.pk: Decimal("0.75"), self.united.pk: Decimal(5) / 3},
        )

    def test_a_new_shipper_charges_the_average_of_the_others(self):
        new = create_shipper()
        self.assertEqual(get_freight_rates()[new.pk], Decimal("35.75") / 44)

    def test_an_estimate_is_in_cents(self):
        self.assertEqual(estimate_freight(self.united, 10), Decimal("16.67"))


class NoOrdersTest(TestCase):
    def test_nobody_charges_anything_before_the_first_order(self):
        self.assertEqual(estimate_freight(create_shipper(), 10), Decimal(0))
