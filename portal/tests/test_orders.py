"""Tests for what customers do with their own orders: look, order, order again and cancel."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone

from main.models import CancelledOrder, Order, Origin, Product
from main.services import orders
from main.tests.factories import create_customer, create_user
from main.tests.page_reader import (
    read_fields,
    read_links,
    read_messages,
    read_table,
    read_tables,
    read_text,
)

from .base import PortalTestCase
from .factories import create_buyer, create_quote, make_offer


class OwnOrdersTest(PortalTestCase):
    def setUp(self):
        self.client.force_login(self.buyer)

    def test_the_front_page_of_a_customer(self):
        open_order = self.place_order(self.buyer)
        self.place_order(self.other_buyer)
        for customer in (self.alfreds, self.berglunds):
            make_offer(create_quote(customer, {self.chai: 1}), self.seller)
        yesterday = timezone.localdate() - timedelta(days=1)
        make_offer(create_quote(self.alfreds, {self.chai: 1}), self.seller, valid_until=yesterday)

        response = self.client.get("/", follow=True)
        self.assertRedirects(response, "/portal/")
        self.assertEqual(
            [(figure.label, figure.value) for figure in response.context["figures"]],
            [
                ("Open orders", "1"), ("Offers for you", "1"),
                ("Orders so far", "2"), ("Ordered for", "$340.75"),
            ],
        )
        self.assertEqual(
            read_table(response),
            [
                ["Order", "Date", "Status", "Value"],
                [str(open_order.pk), timezone.localdate().isoformat(), "Open", "$90.00"],
                [str(self.own_order.pk), "1997-01-01", "Shipped", "$250.75"],
            ],
        )
        self.assertContains(response, "Nancy Davolio")

    def test_the_list_has_the_customers_own_orders(self):
        cancelled = self.place_order(self.buyer)
        orders.cancel_order(cancelled.pk, cancelled_by=self.seller)
        orders.cancel_order(self.place_order(self.other_buyer).pk, cancelled_by=self.seller)
        today = timezone.localdate().isoformat()
        response = self.client.get("/portal/orders/")
        self.assertEqual(
            read_tables(response),
            [
                [
                    ["Order", "Date", "Shipper", "Required by", "Shipped", "Status", "Value"],
                    [
                        str(self.own_order.pk), "1997-01-01", "United Package",
                        "1997-01-15", "1997-01-05", "Shipped", "$250.75",
                    ],
                ],
                [
                    ["Order", "Ordered", "Cancelled", "Value"],
                    [str(cancelled.pk), today, today, "$90.00"],
                ],
            ],
        )
        self.assertNotContains(response, "seller")

    def test_an_order_is_an_invoice_without_links_to_the_office(self):
        response = self.client.get(f"/portal/orders/{self.own_order.pk}/")
        self.assertEqual(
            read_table(response),
            [
                ["Product", "Quantity", "Unit price", "Discount", "Amount"],
                ["Chai", "10", "$14.40", "-", "$144.00"],
                ["Gumbo", "5", "$21.35", "-", "$106.75"],
                ["Order value", "$250.75"],
                ["Freight", "$15.00"],
                ["To pay", "$265.75"],
            ],
        )
        self.assertIn("Sales contact Nancy Davolio", read_text(response))
        links = read_links(response)
        self.assertEqual([link for link in links if link.startswith(("/customers", "/employees"))], [])

    def test_an_order_of_another_customer_is_not_there(self):
        order = self.place_order(self.other_buyer)
        answers = {
            "look": self.client.get(f"/portal/orders/{order.pk}/"),
            "again": self.client.get("/portal/orders/new/", {"again": order.pk}),
            "cancel": self.client.post(f"/portal/orders/{order.pk}/cancel/"),
        }
        for action, response in answers.items():
            with self.subTest(action=action):
                self.assertEqual(response.status_code, 404)
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())


class PlaceOrderTest(PortalTestCase):
    def setUp(self):
        self.client.force_login(self.buyer)

    def _fill_in(
        self, *lines: tuple[Product, object], address: str = "/portal/orders/new/", **values: object
    ) -> HttpResponse:
        """Send the form with products and quantities."""
        data = {
            "shipper": self.speedy.pk,
            "required_date": timezone.localdate() + timedelta(days=14),
            "lines-TOTAL_FORMS": len(lines),
            "lines-INITIAL_FORMS": 0,
        }
        for number, (product, quantity) in enumerate(lines):
            data |= {f"lines-{number}-product": product.pk, f"lines-{number}-quantity": quantity}
        return self.client.post(address, data | values)

    def _press(self, button: str, review: HttpResponse) -> HttpResponse:
        """Press one of the two buttons under the question whether the order is right."""
        fields = read_fields(review)
        for other_button in {"agreed", "change"} - {button}:
            del fields[other_button]
        return self.client.post("/portal/orders/new/", fields, follow=True)

    def _assert_nothing_is_ordered(self) -> None:
        self.assertEqual(Order.objects.count(), 2)
        self.assertEqual(self.stock(), {"Chai": 39, "Syrup": 13})

    def test_an_order_is_placed_once_the_customer_agrees_to_the_amount(self):
        review = self._fill_in((self.chai, 5), (self.syrup, 3))
        amounts = [
            ["Product", "Quantity", "Unit price", "Discount", "Amount"],
            ["Chai", "5", "$18.00", "-", "$90.00"],
            ["Syrup", "3", "$10.00", "-", "$30.00"],
            ["Order value", "$120.00"],
            ["Freight", "$4.00"],
            ["To pay", "$124.00"],
        ]
        self.assertEqual(read_table(review), amounts)
        self._assert_nothing_is_ordered()

        response = self._press("agreed", review)
        order = Order.objects.latest("pk")
        self.assertRedirects(response, f"/portal/orders/{order.pk}/")
        self.assertEqual(read_messages(response), [f"Thank you. Order {order.pk} is placed."])
        self.assertEqual(read_table(response), amounts)
        self.assertEqual(
            (order.customer, order.employee, order.ship_via, order.required_date),
            (self.alfreds, self.nancy, self.speedy, timezone.localdate() + timedelta(days=14)),
        )
        self.assertEqual(
            (order.placement.origin, order.placement.placed_by), (Origin.PORTAL, self.buyer)
        )
        self.assertEqual(self.stock(), {"Chai": 34, "Syrup": 10})

    def test_the_customer_sees_where_and_when_it_comes(self):
        self.alfreds.address, self.alfreds.postal_code = "2743 Bering St.", "99508"
        self.alfreds.city, self.alfreds.region, self.alfreds.country = "Anchorage", "AK", "USA"
        self.alfreds.save()
        review = self._fill_in((self.chai, 5), required_date="2099-02-01")
        self.assertIn(
            "Ship to Alfreds 2743 Bering St. 99508 Anchorage AK USA "
            "Shipper Speedy Express Required by 1 February 2099",
            read_text(review),
        )

    def test_the_office_sees_who_ordered(self):
        self._press("agreed", self._fill_in((self.chai, 5)))
        self.client.force_login(self.seller)
        response = self.client.get(f"/orders/{Order.objects.latest('pk').pk}/")
        self.assertIn("Placed in the customer portal by buyer", read_text(response))

    def test_a_new_price_is_shown_before_the_order_is_placed(self):
        review = self._fill_in((self.chai, 5))
        self.assertNotContains(review, "The amount has changed")
        Product.objects.filter(pk=self.chai.pk).update(unit_price=Decimal("20.00"))
        review = self._press("agreed", review)
        self.assertContains(review, "The amount has changed since you saw it.")
        self.assertEqual(read_table(review)[-1], ["To pay", "$102.50"])
        self._assert_nothing_is_ordered()

        self._press("agreed", review)
        self.assertEqual(Order.objects.latest("pk").details.get().unit_price, Decimal("20.00"))

    def test_going_back_keeps_what_was_filled_in(self):
        page = self._press("change", self._fill_in((self.syrup, 3), (self.chai, 5)))
        fields = read_fields(page)
        self.assertEqual((fields["lines-0-quantity"], fields["lines-1-quantity"]), ("3", "5"))
        for chosen in ("Syrup, $10.00, 13 in stock", "Chai, $18.00, 39 in stock"):
            self.assertContains(page, f"selected>{chosen}</option>")
        self.assertContains(page, "selected>Speedy Express, about $0.50 per unit</option>")
        self._assert_nothing_is_ordered()

    def test_nobody_orders_more_than_there_is(self):
        self.assertContains(self._fill_in((self.syrup, 14)), "Only 13 in stock.")
        review = self._fill_in((self.syrup, 13))
        Product.objects.filter(pk=self.syrup.pk).update(units_in_stock=12)
        self.assertContains(self._press("agreed", review), "Only 12 in stock.")
        self.assertEqual(Order.objects.count(), 2)

    def test_customers_do_not_choose_their_own_discount_or_freight(self):
        review = self._fill_in((self.chai, 5), **{"lines-0-discount": "0.25", "freight": "0"})
        self.assertEqual(read_table(review)[-1], ["To pay", "$92.50"])

    def test_a_mistake_is_explained(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        mistakes = [
            ([], {}, "Choose at least one product."),
            ([(self.gumbo, 1)], {}, "Select a valid choice."),
            ([(self.chai, 1)], {"required_date": yesterday}, "This date has already passed."),
        ]
        for lines, values, explanation in mistakes:
            with self.subTest(explanation=explanation):
                self.assertContains(self._fill_in(*lines, **values), explanation)

    def test_ordering_again_starts_with_what_is_still_for_sale(self):
        page = self.client.get("/portal/orders/new/", {"again": self.own_order.pk})
        self.assertEqual(read_messages(page), ["Not for sale anymore: Gumbo."])
        self.assertContains(page, "selected>Chai, $18.00, 39 in stock</option>")
        self.assertContains(page, "selected>United Package, about $1.00 per unit</option>")
        quantities = [
            value for name, value in read_fields(page).items() if name.endswith("-quantity")
        ]
        # The last one belongs to the row that the button for another product copies
        self.assertEqual(quantities, ["10", "", "", "", ""])

    def test_rows_that_are_sent_as_they_started_count(self):
        again = f"/portal/orders/new/?again={self.own_order.pk}"
        review = self._fill_in((self.chai, 10), address=again)
        self.assertEqual(read_table(review)[1], ["Chai", "10", "$18.00", "-", "$180.00"])
        self.assertEqual(read_messages(review), [])
        for form in ("orders", "quotes"):
            with self.subTest(form=form):
                address = f"/portal/{form}/new/?product={self.chai.pk}"
                response = self._fill_in((self.chai, ""), address=address)
                self.assertContains(response, "This field is required.")

    def test_a_product_leads_to_an_order_and_a_quote(self):
        addresses = [f"/portal/orders/new/?product={self.chai.pk}", f"/portal/quotes/new/?product={self.chai.pk}"]
        links = read_links(self.client.get(f"/products/{self.chai.pk}/"))
        for address in addresses:
            with self.subTest(address=address):
                self.assertIn(address, links)
                self.assertContains(self.client.get(address), "selected>Chai, $18.00, 39 in stock</option>")

    def test_only_customers_order_and_only_what_is_for_sale(self):
        visits = [
            (self.buyer, self.gumbo), (self.seller, self.chai),
            (create_user("someone", roles=()), self.chai),
        ]
        for account, product in visits:
            with self.subTest(account=account):
                self.client.force_login(account)
                response = self.client.get(f"/products/{product.pk}/")
                self.assertNotContains(response, f"?product={product.pk}")

    def test_the_first_order_of_a_new_customer_has_no_contact_yet(self):
        paris = create_customer(customer_id="PARIS", company_name="Paris")
        self.client.force_login(create_buyer(paris, "marie"))
        self.assertContains(self.client.get("/portal/"), "You haven't ordered anything yet.")
        self.assertContains(self.client.get("/portal/orders/"), "You haven't ordered anything yet.")
        response = self._press("agreed", self._fill_in((self.chai, 1)))
        self.assertIn("Sales contact - ", read_text(response))
        self.assertIsNone(Order.objects.get(customer=paris).employee)


class CancelTest(PortalTestCase):
    def setUp(self):
        self.client.force_login(self.buyer)

    def _has_button(self, order: Order) -> bool:
        return f"/portal/orders/{order.pk}/cancel/" in self.client.get(f"/portal/orders/{order.pk}/").content.decode()

    def test_a_customer_cancels_an_open_order(self):
        order = self.place_order(self.buyer)
        self.assertTrue(self._has_button(order))
        response = self.client.post(f"/portal/orders/{order.pk}/cancel/", follow=True)
        self.assertRedirects(response, "/portal/orders/")
        self.assertEqual(read_messages(response), [f"Order {order.pk} is cancelled."])
        self.assertFalse(Order.objects.filter(pk=order.pk).exists())
        self.assertEqual(CancelledOrder.objects.get().cancelled_by, self.buyer)
        self.assertEqual(self.stock(), {"Chai": 39, "Syrup": 13})

    def test_orders_that_only_the_office_can_cancel(self):
        shipped = self.place_order(self.buyer)
        orders.ship_order(shipped.pk)
        by_phone = self.place_order(self.seller, origin=Origin.STAFF)
        for order in (shipped, by_phone, self.own_order):
            with self.subTest(order=order):
                self.assertFalse(self._has_button(order))
                response = self.client.post(f"/portal/orders/{order.pk}/cancel/", follow=True)
                self.assertRedirects(response, f"/portal/orders/{order.pk}/")
                self.assertEqual(
                    read_messages(response),
                    [f"Order {order.pk} can't be cancelled here. Ask your contact."],
                )

    def test_a_link_can_not_cancel(self):
        order = self.place_order(self.buyer)
        self.assertEqual(self.client.get(f"/portal/orders/{order.pk}/cancel/").status_code, 405)
