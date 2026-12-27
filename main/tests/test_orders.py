"""Tests for the orders: the list, the page of one order, and placing, shipping and cancelling."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import User
from django.http import HttpResponse
from django.test import TestCase
from django.utils import timezone

from stock.models import StockMovement

from ..models import CancelledOrder, Order, OrderDetail, Origin, PlacedOrder, Product
from ..services import orders
from ..services.orders import NewLine
from .factories import (
    create_customer,
    create_employee,
    create_line,
    create_order,
    create_product,
    create_sales,
    create_shipper,
    create_user,
)
from .page_reader import read_links, read_messages, read_table, read_text


def _ledger() -> list[tuple[str, str, int, int]]:
    """Every change in the stock: product, reason, units and order number."""
    movements = StockMovement.objects.order_by("pk")
    return list(movements.values_list("product__product_name", "reason", "quantity", "order_id"))


class OrderListTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)

    def _shown_orders(self, **query: str) -> list[str]:
        return [row[0] for row in read_table(self.client.get("/orders/", query))[1:]]

    def test_the_list_has_one_row_per_order_with_the_newest_first(self):
        self.assertEqual(
            read_table(self.client.get("/orders/")),
            [
                ["Order", "Date", "Customer", "Employee", "Shipper", "Required by", "Shipped", "Status", "Value"],
                ["4", "1998-03-02", "Berglunds", "Nancy Davolio", "Speedy Express", "1998-03-30", "-", "Overdue", "$81.03"],
                ["3", "1998-01-20", "Alfreds", "Andrew Fuller", "Speedy Express", "1998-02-17", "1998-01-22", "Shipped", "$360.00"],
                ["2", "1997-03-05", "Berglunds", "Andrew Fuller", "United Package", "1997-04-02", "1997-04-10", "Shipped late", "$60.85"],
                ["1", "1997-01-10", "Alfreds", "Nancy Davolio", "Speedy Express", "1997-02-07", "1997-01-14", "Shipped", "$168.61"],
            ],
        )

    def test_the_buttons_above_the_list_filter_and_count(self):
        self.assertContains(self.client.get("/orders/"), "All (4)")
        self.assertContains(self.client.get("/orders/"), "Open (1)")
        self.assertContains(self.client.get("/orders/"), "Shipped late (1)")
        self.assertEqual(self._shown_orders(status="open"), ["4"])
        create_order(shipped_date=None, required_date=timezone.localdate())
        self.assertContains(self.client.get("/orders/"), "Open (2)")
        self.assertContains(self.client.get("/orders/"), "Overdue (1)")
        self.assertEqual(self._shown_orders(status="overdue"), ["4"])
        self.assertEqual(self._shown_orders(status="shipped_late"), ["2"])
        self.assertEqual(self._shown_orders(status="something else"), ["4", "3", "2", "1", "5"])

    def test_the_button_of_the_chosen_status_stands_out(self):
        chosen = {"": "All", "open": "Open", "shipped_late": "Shipped late", "something else": "All"}
        for status, title in chosen.items():
            with self.subTest(status=status):
                buttons = self.client.get("/orders/", {"status": status}).context["status_buttons"]
                self.assertEqual([button.title for button in buttons if button.is_chosen], [title])

    def test_the_orders_of_one_shipper(self):
        self.assertEqual(self._shown_orders(shipper="1"), ["4", "3", "1"])
        self.assertEqual(self._shown_orders(shipper="1", status="shipped_late"), [])
        self.assertEqual(self.client.get("/orders/", {"shipper": "99"}).status_code, 404)

    def test_an_order_with_nothing_filled_in(self):
        create_order(
            customer=None, employee=None, ship_via=None,
            order_date=None, required_date=None, shipped_date=None, freight=None,
        )
        rows = read_table(self.client.get("/orders/"))
        self.assertIn(["5", "-", "-", "-", "-", "-", "-", "Open", "$0.00"], rows)
        self.assertContains(self.client.get("/orders/5/"), "Order 5")


class OrderPageTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)

    def test_the_lines_and_the_amount_to_pay(self):
        self.assertEqual(
            read_table(self.client.get("/orders/1/")),
            [
                ["Product", "Quantity", "Unit price", "Discount", "Amount"],
                ["Chai", "10", "$14.40", "-", "$144.00"],
                ["Aniseed Syrup", "3", "$9.65", "15%", "$24.61"],
                ["Order value", "$168.61"],
                ["Freight", "$10.25"],
                ["To pay", "$178.86"],
            ],
        )

    def test_an_order_that_does_not_exist(self):
        self.assertEqual(self.client.get("/orders/99/").status_code, 404)


class NewOrderTest(TestCase):
    """Placing an order through the form."""

    @classmethod
    def setUpTestData(cls):
        cls.seller = create_user("seller", roles=("Sales",))
        cls.customer = create_customer(
            address="Obere Str. 57", city="Berlin", region="BE", postal_code="12209", country="Germany"
        )
        cls.employee = create_employee()
        cls.shipper = create_shipper()
        cls.chai = create_product(product_name="Chai", unit_price=Decimal("18.00"), units_in_stock=39)
        cls.syrup = create_product(product_name="Syrup", unit_price=Decimal("9.65"), units_in_stock=13)
        create_order(order_id=11077)

    def setUp(self):
        self.client.force_login(self.seller)

    def _place(self, *lines: tuple[Any, ...], **values: Any) -> HttpResponse:
        """Send the form. A line is a product, a quantity and, if there is one, a discount."""
        data = {
            "customer": self.customer.pk,
            "employee": self.employee.pk,
            "shipper": self.shipper.pk,
            "required_date": timezone.localdate() + timedelta(days=14),
            "freight": "12.50",
            "lines-TOTAL_FORMS": len(lines),
            "lines-INITIAL_FORMS": 0,
        }
        for number, (product, quantity, *discount) in enumerate(lines):
            data |= {
                f"lines-{number}-product": product and product.pk or "",
                f"lines-{number}-quantity": quantity,
                f"lines-{number}-discount": discount[0] if discount else "0",
            }
        return self.client.post("/orders/new/", data | values, follow=True)

    def _stock(self) -> dict[str, int]:
        return dict(Product.objects.values_list("product_name", "units_in_stock"))

    def test_an_order_gets_the_next_number_and_todays_date_and_prices(self):
        response = self._place((self.chai, 5), (self.syrup, 3, "0.15"))

        self.assertRedirects(response, "/orders/11078/")
        self.assertEqual(read_messages(response), ["Order 11078 is placed."])
        order = Order.objects.get(pk=11078)
        self.assertEqual(order.order_date, timezone.localdate())
        self.assertEqual(order.required_date, timezone.localdate() + timedelta(days=14))
        self.assertIsNone(order.shipped_date)
        self.assertEqual(
            (order.customer, order.employee, order.ship_via, order.freight),
            (self.customer, self.employee, self.shipper, Decimal("12.50")),
        )
        self.assertEqual(
            (
                order.ship_name, order.ship_address, order.ship_city, order.ship_region,
                order.ship_postal_code, order.ship_country,
            ),
            ("Test Company", "Obere Str. 57", "Berlin", "BE", "12209", "Germany"),
        )
        self.assertEqual(order.placement.placed_by, self.seller)
        self.assertEqual(order.placement.origin, Origin.STAFF)
        self.assertEqual(
            read_table(response),
            [
                ["Product", "Quantity", "Unit price", "Discount", "Amount"],
                ["Chai", "5", "$18.00", "-", "$90.00"],
                ["Syrup", "3", "$9.65", "15%", "$24.61"],
                ["Order value", "$114.61"],
                ["Freight", "$12.50"],
                ["To pay", "$127.11"],
            ],
        )

    def test_the_products_leave_the_stock(self):
        self._place((self.chai, 39), (self.syrup, 3))
        self.assertEqual(self._stock(), {"Chai": 0, "Syrup": 10})
        self.assertEqual(
            _ledger(), [("Chai", "sold", -39, 11078), ("Syrup", "sold", -3, 11078)]
        )

    def test_an_order_for_more_than_there_is_changes_nothing(self):
        response = self._place((self.chai, 5), (self.syrup, 14))
        self.assertContains(response, "Only 13 in stock.")
        self.assertEqual(self._stock(), {"Chai": 39, "Syrup": 13})
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(_ledger(), [])

    def test_empty_rows_do_not_count(self):
        self._place((None, ""), (self.chai, 5), (None, ""))
        self.assertEqual(
            list(OrderDetail.objects.values_list("order_id", "product__product_name", "quantity")),
            [(11078, "Chai", 5)],
        )

    def test_a_mistake_is_explained_and_nothing_is_saved(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        gone = create_product(product_name="Gone", discontinued=1)
        priceless = create_product(product_name="Priceless", unit_price=None)
        mistakes = [
            ([(self.chai, 5), (self.chai, 1)], {}, "This product is already on the order."),
            ([(None, "")], {}, "Choose at least one product."),
            ([], {}, "Choose at least one product."),
            ([(self.chai, 1)] + [(None, "")] * 50, {}, "Please submit at most 50 forms."),
            ([(self.chai, 0)], {}, "Ensure this value is greater than or equal to 1."),
            ([(self.chai, 40_000)], {}, "Ensure this value is less than or equal to 32767."),
            ([(self.chai, 1, "0.5")], {}, "Select a valid choice."),
            ([(gone, 1)], {}, "Select a valid choice."),
            ([(priceless, 1)], {}, "Select a valid choice."),
            ([(self.chai, 1)], {"required_date": yesterday}, "This date has already passed."),
            ([(self.chai, 1)], {"freight": "-1"}, "Ensure this value is greater than or equal to 0."),
            ([(self.chai, 1)], {"customer": ""}, "This field is required."),
        ]
        for lines, values, explanation in mistakes:
            with self.subTest(lines=lines, values=values):
                self.assertContains(self._place(*lines, **values), explanation)
        self.assertEqual(Order.objects.count(), 1)

    def test_only_products_for_sale_can_be_chosen(self):
        create_product(product_name="Gone", discontinued=1)
        response = self.client.get("/orders/new/")
        self.assertContains(response, "Chai, $18.00, 39 in stock")
        self.assertNotContains(response, "Gone")

    def test_the_number_of_a_cancelled_order_is_not_used_again(self):
        self._place((self.chai, 1))
        orders.cancel_order(11078, cancelled_by=self.seller)
        self.assertRedirects(self._place((self.chai, 1)), "/orders/11079/")

    def test_the_very_first_order_is_number_1(self):
        Order.objects.all().delete()
        self.assertRedirects(self._place((self.chai, 1)), "/orders/1/")


class PlacedOrderTestCase(TestCase):
    """Has one order that was placed on the site, 5 of 39 Chai, and an open one of Northwind."""

    @classmethod
    def setUpTestData(cls):
        cls.seller = create_user("seller", roles=("Sales",))
        cls.chai = create_product(product_name="Chai", units_in_stock=39)
        cls.old_order = create_order(shipped_date=None)
        create_line(cls.old_order, cls.chai, quantity=7)
        cls.placed_order = cls.place_order(cls.seller, cls.chai)

    @staticmethod
    def place_order(seller: User, product: Product) -> Order:
        example = Order.objects.first()
        return orders.place_order(
            origin=Origin.STAFF,
            placed_by=seller,
            customer=example.customer,
            employee=example.employee,
            shipper=example.ship_via,
            required_date=date(2030, 1, 1),
            freight=Decimal(0),
            lines=[NewLine(product.pk, 5)],
        )

    def assert_stock(self, units: int) -> None:
        self.chai.refresh_from_db()
        self.assertEqual(self.chai.units_in_stock, units)


class ShipAndCancelTest(PlacedOrderTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.manager = create_user("manager", roles=("Sales", "Warehouse"))

    def setUp(self):
        self.client.force_login(self.manager)

    def test_shipping_an_order_sets_todays_date(self):
        response = self.client.post(f"/orders/{self.placed_order.pk}/ship/", follow=True)
        self.assertRedirects(response, f"/orders/{self.placed_order.pk}/")
        self.assertEqual(read_messages(response), [f"Order {self.placed_order.pk} is shipped."])
        self.placed_order.refresh_from_db()
        self.assertEqual(self.placed_order.shipped_date, timezone.localdate())
        self.assert_stock(34)

    def test_cancelling_an_order_removes_it_and_puts_its_products_back(self):
        self.assert_stock(34)
        response = self.client.post(f"/orders/{self.placed_order.pk}/cancel/", follow=True)
        self.assertRedirects(response, "/orders/")
        self.assertEqual(
            read_messages(response),
            [f"Order {self.placed_order.pk} is cancelled and its products are back in stock."],
        )
        self.assertEqual(list(Order.objects.all()), [self.old_order])
        self.assertEqual(OrderDetail.objects.count(), 1)
        self.assertEqual(PlacedOrder.objects.count(), 0)
        self.assert_stock(39)
        self.assertEqual(
            _ledger(),
            [
                ("Chai", "sold", -5, self.placed_order.pk),
                ("Chai", "cancelled", 5, self.placed_order.pk),
            ],
        )

    def test_a_cancelled_order_leaves_a_record(self):
        orders.cancel_order(self.placed_order.pk, cancelled_by=self.manager)
        record = CancelledOrder.objects.get()
        self.assertEqual(
            (record.order_id, record.customer, record.order_date, record.value, record.cancelled_by),
            (
                self.placed_order.pk, self.placed_order.customer, timezone.localdate(),
                Decimal("99.95"), self.manager,
            ),
        )

    def test_cancelling_counts_an_unknown_stock_as_empty(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=None)
        self.client.post(f"/orders/{self.placed_order.pk}/cancel/")
        self.assert_stock(5)

    def test_an_order_stays_when_its_products_no_longer_fit_in_the_stock(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=32_763)
        response = self.client.post(f"/orders/{self.placed_order.pk}/cancel/", follow=True)
        self.assertEqual(
            read_messages(response), [f"Order {self.placed_order.pk} can't be cancelled."]
        )
        self.assertEqual(PlacedOrder.objects.get().order, self.placed_order)
        self.assertEqual(CancelledOrder.objects.count(), 0)
        self.assert_stock(32_763)

    def test_a_shipped_order_can_not_be_shipped_or_cancelled(self):
        Order.objects.filter(pk=self.placed_order.pk).update(shipped_date=date(2026, 1, 1))
        for action, done in (("ship", "shipped"), ("cancel", "cancelled")):
            with self.subTest(action=action):
                response = self.client.post(f"/orders/{self.placed_order.pk}/{action}/", follow=True)
                self.assertEqual(
                    read_messages(response), [f"Order {self.placed_order.pk} can't be {done}."]
                )
        self.placed_order.refresh_from_db()
        self.assertEqual(self.placed_order.shipped_date, date(2026, 1, 1))
        self.assert_stock(34)

    def test_northwinds_own_orders_stay_as_they_are(self):
        for action, done in (("ship", "shipped"), ("cancel", "cancelled")):
            with self.subTest(action=action):
                response = self.client.post(f"/orders/{self.old_order.pk}/{action}/", follow=True)
                self.assertEqual(read_messages(response), [f"Order {self.old_order.pk} can't be {done}."])
        self.old_order.refresh_from_db()
        self.assertIsNone(self.old_order.shipped_date)

    def test_a_link_can_not_ship_or_cancel(self):
        for action in ("ship", "cancel"):
            with self.subTest(action=action):
                response = self.client.get(f"/orders/{self.placed_order.pk}/{action}/")
                self.assertEqual(response.status_code, 405)


class PlacedByTest(PlacedOrderTestCase):
    def test_the_page_tells_where_an_order_came_from(self):
        self.client.force_login(self.seller)
        sources = {
            Origin.STAFF: "Placed on this site by seller,",
            Origin.PORTAL: "Placed in the customer portal by seller,",
            Origin.SIMULATOR: "Placed by the simulator.",
        }
        for origin, source in sources.items():
            with self.subTest(origin=origin):
                PlacedOrder.objects.update(origin=origin)
                page = self.client.get(f"/orders/{self.placed_order.pk}/")
                self.assertIn(source, read_text(page))
        page = self.client.get(f"/orders/{self.old_order.pk}/")
        self.assertNotIn("Placed", read_text(page))


class RolesTest(PlacedOrderTestCase):
    """Who may place, ship and cancel."""

    def _answers(self) -> dict[str, int]:
        """The answer to each action, with shipping and cancelling an order that isn't there."""
        return {
            "place": self.client.get("/orders/new/").status_code,
            "ship": self.client.post("/orders/99/ship/").status_code,
            "cancel": self.client.post("/orders/99/cancel/").status_code,
        }

    def _buttons(self, order: Order) -> set[str]:
        page = self.client.get(f"/orders/{order.pk}/").content.decode()
        return {action for action in ("ship", "cancel") if f"/orders/{order.pk}/{action}/" in page}

    def test_each_role_may_only_do_its_own_part(self):
        roles = [
            ((), {"place": 403, "ship": 403, "cancel": 403}),
            (("Sales",), {"place": 200, "ship": 403, "cancel": 302}),
            (("Warehouse",), {"place": 403, "ship": 302, "cancel": 403}),
        ]
        for number, (role, answers) in enumerate(roles):
            with self.subTest(role=role):
                self.client.force_login(create_user(f"user{number}", roles=role))
                self.assertEqual(self._answers(), answers)

    def test_a_visitor_has_to_sign_in_first(self):
        for address in ("/orders/new/", "/orders/1/ship/", "/orders/1/cancel/"):
            with self.subTest(address=address):
                self.assertRedirects(self.client.post(address), f"/login/?next={address}")

    def test_the_page_only_shows_the_buttons_someone_can_use(self):
        roles = [(("Office",), set()), (("Sales",), {"cancel"}), (("Warehouse",), {"ship"})]
        for number, (role, buttons) in enumerate(roles):
            with self.subTest(role=role):
                self.client.force_login(create_user(f"user{number}", roles=role))
                self.assertEqual(self._buttons(self.placed_order), buttons)
                self.assertEqual(self._buttons(self.old_order), set())
                can_place = "/orders/new/" in read_links(self.client.get("/orders/"))
                self.assertEqual(can_place, role == ("Sales",))

    def test_a_shipped_order_has_no_buttons_left(self):
        self.client.force_login(create_user("boss", is_superuser=True))
        self.assertEqual(self._buttons(self.placed_order), {"ship", "cancel"})
        orders.ship_order(self.placed_order.pk)
        self.assertEqual(self._buttons(self.placed_order), set())


