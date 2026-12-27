"""What the tests of the customer portal start with."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase

from main.models import Customer, Order, Origin, Product
from main.services import orders
from main.services.orders import NewLine
from main.tests.factories import (
    create_customer,
    create_employee,
    create_line,
    create_order,
    create_product,
    create_shipper,
    create_user,
)

from .factories import create_buyer


class PortalTestCase(TestCase):
    """
    Two customers, each with an account and one of Northwind's own orders.

    Alfreds got 15 units for a freight of $15.00 with United Package, and Berglunds got 20 units for
    $10.00 with Speedy Express. Nobody can order Gumbo anymore.
    """

    @classmethod
    def setUpTestData(cls):
        cls.alfreds = create_customer(customer_id="ALFKI", company_name="Alfreds", city="Berlin")
        cls.berglunds = create_customer(customer_id="BERGS", company_name="Berglunds", city="Luleå")
        cls.nancy = create_employee(first_name="Nancy", last_name="Davolio")
        cls.andrew = create_employee(first_name="Andrew", last_name="Fuller")
        cls.speedy = create_shipper(company_name="Speedy Express")
        cls.united = create_shipper(company_name="United Package")
        cls.chai = create_product(product_name="Chai", unit_price=Decimal("18.00"), units_in_stock=39)
        cls.syrup = create_product(product_name="Syrup", unit_price=Decimal("10.00"), units_in_stock=13)
        cls.gumbo = create_product(product_name="Gumbo", unit_price=Decimal("21.35"), discontinued=1)

        cls.own_order = create_order(
            customer=cls.alfreds, employee=cls.nancy, ship_via=cls.united, freight=Decimal("15.00")
        )
        create_line(cls.own_order, cls.chai, unit_price=Decimal("14.40"), quantity=10)
        create_line(cls.own_order, cls.gumbo, quantity=5)
        cls.other_order = create_order(
            customer=cls.berglunds, employee=cls.andrew, ship_via=cls.speedy, freight=Decimal("10.00")
        )
        create_line(cls.other_order, cls.syrup, quantity=20)

        cls.buyer = create_buyer(cls.alfreds)
        cls.other_buyer = create_buyer(cls.berglunds, "other_buyer")
        cls.seller = create_user("seller", roles=("Sales",))

    def place_order(self, placed_by: User, *, origin: Origin = Origin.PORTAL) -> Order:
        """An open order for 5 Chai, for the customer of this account or else for Alfreds."""
        access = getattr(placed_by, "customer_access", None)
        customer: Customer = access.customer if access else self.alfreds
        return orders.place_order(
            customer=customer,
            employee=self.nancy,
            shipper=self.speedy,
            required_date=date(2030, 1, 1),
            freight=Decimal("2.50"),
            lines=[NewLine(self.chai.pk, 5)],
            origin=origin,
            placed_by=placed_by,
        )

    def stock(self) -> dict[str, int]:
        """The units of every product that is still for sale."""
        for_sale = Product.objects.filter(discontinued=0)
        return dict(for_sale.values_list("product_name", "units_in_stock"))
