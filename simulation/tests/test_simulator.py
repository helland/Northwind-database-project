"""Tests for the simulator: moving Northwind's dates, what happens on a day, and taking it back."""

from __future__ import annotations

import logging
import sys
from datetime import date, timedelta
from decimal import Decimal
from importlib import import_module
from io import StringIO
from threading import enumerate as running_threads
from unittest import mock

from django.apps import apps
from django.core.management import CommandError, call_command
from django.http import HttpResponse
from django.test import TestCase

from main.models import Order, Origin, Product, ProductList
from main.services import orders
from main.services.orders import NewLine
from main.tests.factories import (
    create_customer,
    create_employee,
    create_line,
    create_order,
    create_product,
    create_shipper,
    create_supplier,
    create_user,
)
from main.tests.page_reader import read_text
from portal.services import access, quotes
from portal.tests.factories import create_buyer, create_quote, make_offer
from stock.models import Purchase, StockMovement
from stock.services import ledger, purchases
from stock.tests.factories import create_purchase

from .. import background
from ..admin import SimulationAdmin
from ..models import Simulation
from .clock import today_is

ONE_DAY = timedelta(days=1)

LAST_DAY = date(1998, 5, 6)
STARTED_ON = date(2026, 5, 6)

THURSDAY = date(2026, 5, 7)
FRIDAY = date(2026, 5, 8)
MONDAY = date(2026, 5, 11)
TUESDAY = date(2026, 5, 12)


class SimulatorTestCase(TestCase):
    """
    A Northwind that got the same order on every weekday of its last 90 days.

    Each order is for 10 Chai with a discount of 10% and for 5 Gumbo, which nobody can order
    anymore. An order shipped after three days, so those of the last three days are still open.
    """

    @classmethod
    def setUpTestData(cls):
        cls.administrator = create_user("admin", is_staff=True, is_superuser=True)
        cls.customer = create_customer(company_name="Alfreds")
        cls.employee = create_employee(
            birth_date=date(1948, 12, 8), hire_date=date(1992, 5, 1), notes="BA in 1970, 206 visits."
        )
        cls.shipper = create_shipper()
        cls.supplier = create_supplier()
        cls.chai = create_product(
            product_name="Chai", unit_price=Decimal("18.00"), units_in_stock=500, units_on_order=0
        )
        cls.gumbo = create_product(product_name="Gumbo", units_on_order=0, discontinued=1)
        for days_ago in reversed(range(90)):
            day = LAST_DAY - days_ago * ONE_DAY
            if day.weekday() < 5:
                order = create_order(
                    order_date=day,
                    required_date=day + 28 * ONE_DAY,
                    shipped_date=day + 3 * ONE_DAY if days_ago >= 3 else None,
                    freight=Decimal("7.50"),
                )
                create_line(order, cls.chai, unit_price=Decimal("14.40"), quantity=10, discount=0.1)
                create_line(order, cls.gumbo, quantity=5)
        cls.first_order = Order.objects.earliest("pk")

    def bring_to(self, day: date) -> str:
        """Run the command on this day and return what it says."""
        output = StringIO()
        with today_is(day):
            call_command("bring_to_today", stdout=output)
        return output.getvalue()

    def place_order(self, units: int, **values: object) -> Order:
        """An order for Chai that someone at Northwind placed, unless the values say otherwise."""
        defaults = {"required_date": MONDAY, "freight": Decimal(3), "origin": Origin.STAFF}
        return orders.place_order(
            customer=self.customer, employee=self.employee, shipper=self.shipper,
            lines=[NewLine(self.chai.pk, units)], **defaults | values,
        )

    def units(self) -> tuple[int, int]:
        """Units of Chai in stock and on order."""
        self.chai.refresh_from_db()
        return self.chai.units_in_stock, self.chai.units_on_order


class BringToTodayTest(SimulatorTestCase):
    def test_northwinds_own_dates_move_and_keep_their_day_of_the_week(self):
        on_its_way = create_purchase(
            {self.chai: 40}, origin=Origin.NORTHWIND, on=LAST_DAY, expected_on=date(1998, 5, 20)
        )
        # The 28 years of days until 2054 make no difference here
        no_days = mock.patch("simulation.services.days.catch_up", return_value=0)
        for today, years in ((THURSDAY, 28), (date(2054, 5, 5), 28), (date(2054, 5, 7), 56)):
            with self.subTest(today=today), no_days:
                output = self.bring_to(today)
                self.assertIn(f"moved {years} years. Its own last order is of {1998 + years}-05-06.", output)
                order = Order.objects.get(pk=self.first_order.pk)
                self.assertEqual(
                    (order.order_date, order.required_date, order.shipped_date),
                    (date(1998 + years, 2, 6), date(1998 + years, 3, 6), date(1998 + years, 2, 9)),
                )
                self.assertEqual(order.order_date.weekday(), self.first_order.order_date.weekday())
                on_its_way.refresh_from_db()
                self.assertEqual(
                    (on_its_way.ordered_on, on_its_way.expected_on),
                    (date(1998 + years, 5, 6), date(1998 + years, 5, 20)),
                )
                self.employee.refresh_from_db()
                self.assertEqual(
                    (self.employee.birth_date, self.employee.hire_date, self.employee.notes),
                    (
                        date(1948 + years, 12, 8), date(1992 + years, 5, 1),
                        f"BA in {1970 + years}, 206 visits.",
                    ),
                )
            call_command("restore_northwind", no_input=True, stdout=StringIO())

    def test_what_people_did_before_keeps_its_dates(self):
        order = self.place_order(1, on=date(2026, 1, 5))
        purchase = create_purchase({self.chai: 1}, on=date(2026, 1, 5), expected_on=date(2026, 1, 19))
        self.assertIn("moved 28 years. Its own last order is of 2026-05-06.", self.bring_to(THURSDAY))
        order.refresh_from_db()
        purchase.refresh_from_db()
        self.assertEqual((order.order_date, order.required_date), (date(2026, 1, 5), MONDAY))
        self.assertEqual((purchase.ordered_on, purchase.expected_on), (date(2026, 1, 5), date(2026, 1, 19)))

    def test_a_second_run_only_adds_the_days_since(self):
        self.assertIn("Simulated 2 days.", self.bring_to(FRIDAY))
        output = self.bring_to(TUESDAY)
        self.assertNotIn("moved", output)
        self.assertIn("Simulated 4 days.", output)
        self.assertIn("Simulated 0 days.", self.bring_to(TUESDAY))
        self.first_order.refresh_from_db()
        self.assertEqual(self.first_order.order_date, date(2026, 2, 6))

    def test_an_order_without_products_is_not_one_of_northwinds(self):
        """Someone typed it into the admin, which can't add the products."""
        typed_in = create_order(order_date=date(2026, 1, 5))
        output = self.bring_to(TUESDAY)
        self.assertIn("moved 28 years. Its own last order is of 2026-05-06.", output)
        typed_in.refresh_from_db()
        self.assertEqual(typed_in.order_date, date(2026, 1, 5))
        call_command("restore_northwind", no_input=True, stdout=StringIO())
        typed_in.refresh_from_db()
        self.assertEqual(typed_in.order_date, date(2026, 1, 5))

    def test_without_orders_there_is_nothing_to_go_by(self):
        Order.objects.update(customer=None)
        with self.assertRaisesMessage(CommandError, "There are no orders of Northwind to go by."):
            self.bring_to(TUESDAY)
        self.assertFalse(Simulation.objects.exists())


class DaysTest(SimulatorTestCase):
    def _new_orders(self) -> list[tuple[object, ...]]:
        """Date, wanted date, units, price, discount and freight of the orders of the simulator."""
        placed = Order.objects.filter(placement__origin=Origin.SIMULATOR).order_by("pk")
        return [
            (
                order.order_date, order.required_date, order.freight,
                *((line.product, line.quantity, line.unit_price, line.discount) for line in order.details.all()),
            )
            for order in placed
        ]

    def test_customers_order_again_on_weekdays_what_is_still_for_sale(self):
        self.bring_to(TUESDAY)
        same_again = (Decimal("5.00"), (self.chai, 10, Decimal("18.00"), 0.1))
        self.assertEqual(
            self._new_orders(),
            [(day, day + 28 * ONE_DAY, *same_again) for day in (THURSDAY, FRIDAY, MONDAY, TUESDAY)],
        )
        order = Order.objects.latest("pk")
        self.assertEqual(
            (order.customer, order.employee, order.ship_via, order.ship_name),
            (self.customer, self.employee, self.shipper, "Alfreds"),
        )
        self.assertIsNone(order.placement.placed_by)
        self.assertEqual(self.units(), (460, 0))
        self.assertEqual(
            list(StockMovement.objects.order_by("pk").values_list("product", "quantity", "reason", "moved_on")),
            [(self.chai.pk, -10, "sold", day) for day in (THURSDAY, FRIDAY, MONDAY, TUESDAY)],
        )

    def test_a_customer_with_an_account_orders_for_themselves(self):
        berglunds = create_customer(customer_id="BERGS", company_name="Berglunds")
        Order.objects.filter(pk__gt=self.first_order.pk + 60).update(customer=berglunds)
        create_buyer(self.customer)
        access.invite(berglunds, invited_by=self.administrator)
        self.bring_to(TUESDAY)
        simulated = Order.objects.filter(placement__origin=Origin.SIMULATOR)
        self.assertEqual([order.customer for order in simulated], [berglunds] * 4)

        create_buyer(berglunds, "other_buyer")
        self.bring_to(TUESDAY + ONE_DAY)
        self.assertEqual(simulated.count(), 4)

    def test_an_order_takes_no_more_than_there_is(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=14)
        self.bring_to(MONDAY)
        self.assertEqual(
            [(day, freight, line[1]) for day, _, freight, line in self._new_orders()],
            [(THURSDAY, Decimal("5.00"), 10), (FRIDAY, Decimal("2.00"), 4)],
        )

    def test_a_day_in_the_past_leaves_what_came_in_or_was_sold_later(self):
        """People were faster than the simulator: 100 units came in on Monday, and 95 left on Tuesday."""
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=14)
        self.bring_to(STARTED_ON)
        purchase = create_purchase({self.chai: 100}, on=STARTED_ON, expected_on=MONDAY)
        purchases.receive_goods(purchase.pk, {self.chai.pk: 100}, on=MONDAY)
        self.place_order(95, on=TUESDAY)
        self.bring_to(TUESDAY + ONE_DAY)
        self.assertEqual(
            [(day, line[1]) for day, _, _, line in self._new_orders()],
            [(THURSDAY, 10), (FRIDAY, 4), (MONDAY, 5)],
        )
        self.chai.refresh_from_db()
        self.assertEqual(
            [(row.movement.moved_on, row.stock) for row in ledger.get_history(self.chai)],
            [(TUESDAY, 0), (MONDAY, 95), (MONDAY, 100), (FRIDAY, 0), (THURSDAY, 4)],
        )

    def test_orders_ship_as_long_after_ordering_as_northwinds_own(self):
        """Three days here, or on Monday when that is in a weekend."""
        self.bring_to(TUESDAY)
        shipped = Order.objects.filter(order_date__gte=date(2026, 5, 1)).order_by("order_date")
        self.assertEqual(
            list(shipped.values_list("order_date", "shipped_date")),
            [
                (date(2026, 5, 1), date(2026, 5, 4)),
                (date(2026, 5, 4), THURSDAY),
                (date(2026, 5, 5), FRIDAY),
                (STARTED_ON, MONDAY),
                (THURSDAY, MONDAY),
                (FRIDAY, MONDAY),
                (MONDAY, None),
                (TUESDAY, None),
            ],
        )

    def test_an_order_that_was_open_for_long_does_not_ship_on_the_first_day(self):
        """Longer than the 27 days it was open already, only one order took. That was 30 days."""
        took_long = create_order(order_date=date(1998, 2, 6), shipped_date=date(1998, 3, 8))
        old = create_order(order_date=date(1998, 4, 9), shipped_date=None)
        for order in (took_long, old):
            create_line(order, self.gumbo)
        without_a_date = create_order(order_date=None, shipped_date=None)
        self.bring_to(TUESDAY)
        old.refresh_from_db()
        self.assertEqual((old.order_date, old.shipped_date), (date(2026, 4, 9), MONDAY))
        without_a_date.refresh_from_db()
        self.assertIsNone(without_a_date.shipped_date)

    def test_on_monday_northwind_buys_what_runs_low(self):
        """It has 200 units left then, and 640 in 90 days is the usual."""
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=220)
        self.bring_to(FRIDAY)
        self.assertFalse(Purchase.objects.exists())
        self.bring_to(TUESDAY)
        purchase = Purchase.objects.get()
        self.assertEqual(
            (purchase.supplier, purchase.origin, purchase.placed_by, purchase.ordered_on, purchase.expected_on),
            (self.supplier, Origin.SIMULATOR, None, MONDAY, MONDAY + timedelta(weeks=2)),
        )
        self.assertEqual(self.units(), (180, 230))

    def test_a_product_that_was_sold_out_for_long_is_bought_at_its_usual_pace(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=0)
        never_came = create_purchase({self.chai: 1_000}, on=STARTED_ON, expected_on=MONDAY)
        monday = MONDAY + timedelta(weeks=15)
        self.bring_to(monday - ONE_DAY)
        self.assertEqual(self._new_orders(), [])
        purchases.cancel_purchase(never_came.pk)
        self.bring_to(monday)
        self.assertEqual(self.units(), (0, 430))

    def test_goods_come_in_on_the_expected_day_or_a_few_days_later(self):
        for day in range(8):
            create_purchase(
                {self.chai: 1}, origin=Origin.NORTHWIND,
                on=LAST_DAY - day * ONE_DAY, expected_on=date(1998, 5, 20),
            )
        self.bring_to(date(2026, 5, 19))
        self.assertEqual(self.units(), (410, 8))
        self.bring_to(date(2026, 5, 25))
        self.assertEqual(self.units(), (378, 0))
        came_in = set(Purchase.objects.values_list("closed_on", flat=True))
        self.assertLessEqual(
            came_in, {date(2026, 5, 20), date(2026, 5, 21), date(2026, 5, 22), date(2026, 5, 25)}
        )
        self.assertGreater(len(came_in), 1)

    def test_goods_that_do_not_fit_wait_without_stopping_the_days(self):
        """After five days with 10 units sold there is room for all 50."""
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=ledger.MAX_UNITS)
        purchase = create_purchase(
            {self.chai: 50}, origin=Origin.NORTHWIND, on=LAST_DAY, expected_on=date(1998, 5, 7)
        )
        thursday_after = THURSDAY + timedelta(weeks=1)
        with self.assertLogs("simulation.services.days", logging.WARNING) as logged:
            self.bring_to(thursday_after)
        self.assertIn(f"No room for purchase id={purchase.pk}", logged.output[0])
        purchase.refresh_from_db()
        self.assertEqual(purchase.closed_on, thursday_after)

    def test_what_people_placed_waits_for_people(self):
        for origin in (Origin.STAFF, Origin.PORTAL):
            self.place_order(1, origin=origin, on=STARTED_ON)
        purchase = create_purchase({self.chai: 7}, on=STARTED_ON, expected_on=THURSDAY)
        self.bring_to(date(2026, 5, 29))
        waiting = Order.objects.filter(shipped_date=None, order_date=STARTED_ON)
        self.assertCountEqual(
            waiting.values_list("placement__origin", flat=True), [Origin.STAFF, Origin.PORTAL]
        )
        purchase.refresh_from_db()
        self.assertIsNone(purchase.closed_on)

    def test_the_same_days_go_the_same_way_again(self):
        # No two orders of Northwind are the same here, and they took up to nine days to ship
        for number, order in enumerate(Order.objects.exclude(shipped_date=None)):
            order.details.filter(product=self.chai).update(quantity=number + 1)
            order.shipped_date = min(order.order_date + (number % 9 + 1) * ONE_DAY, LAST_DAY)
            order.save()
        results = []
        for _ in range(2):
            self.bring_to(date(2026, 6, 5))
            shipped = Order.objects.order_by("pk").values_list("pk", "shipped_date")
            results.append((self._new_orders(), list(shipped)))
            call_command("restore_northwind", no_input=True, stdout=StringIO())
        self.assertEqual(results[0], results[1])
        quantities = {line[1] for _, _, _, line in results[0][0]}
        self.assertGreater(len(quantities), 10)


class RestoreTest(SimulatorTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.on_its_way = create_purchase(
            {cls.chai: 40}, origin=Origin.NORTHWIND, on=LAST_DAY, expected_on=date(1998, 5, 20)
        )
        ProductList.objects.create(user=cls.administrator, name="Favourites")
        cls.berglunds = create_customer(customer_id="BERGS", company_name="Berglunds")
        cls.buyer = create_buyer(cls.berglunds)

    def _all_rows(self) -> dict[str, list[tuple[object, ...]]]:
        return {
            model.__name__: sorted(model.objects.values_list(), key=str)
            for app in ("main", "stock", "simulation", "portal")
            for model in apps.get_app_config(app).get_models()
        }

    def _do_business(self) -> None:
        """People and the simulator do everything that changes the database."""
        self.bring_to(date(2026, 6, 16))
        self.place_order(2)
        orders.ship_order(self.place_order(2).pk)
        orders.cancel_order(self.place_order(2).pk, cancelled_by=self.administrator)
        partly = create_purchase({self.chai: 9})
        purchases.receive_goods(partly.pk, {self.chai.pk: 4})
        purchases.cancel_purchase(create_purchase({self.chai: 5}).pk)
        ledger.count_stock(self.chai.pk, 3, counted_by=self.administrator)
        quote = create_quote(self.berglunds, {self.chai: 2})
        make_offer(quote, self.administrator)
        quotes.accept(quote.pk, accepted_by=self.buyer, to_pay=quote.to_pay, required_date=MONDAY)
        create_quote(self.berglunds, {self.chai: 5})

    def _restore(self, *arguments: str, answer: str = "") -> str:
        output = StringIO()
        with mock.patch("builtins.input", return_value=answer):
            call_command("restore_northwind", *arguments, stdout=output)
        return output.getvalue().strip()

    def test_every_row_is_as_it_was(self):
        before = self._all_rows()
        self._do_business()
        changed = ("Order", "OrderDetail", "Product", "Purchase", "CancelledOrder", "Employee", "Quote")
        for name in changed:
            self.assertNotEqual(self._all_rows()[name], before[name], name)
        self.assertEqual(self._restore("--no-input"), "Northwind is as it came.")
        self.assertEqual(self._all_rows(), before)

    def test_a_purchase_of_northwind_that_people_received_or_cancelled_is_on_its_way_again(self):
        before = self._all_rows()
        purchases.receive_goods(self.on_its_way.pk, {self.chai.pk: 15})
        purchases.cancel_purchase(self.on_its_way.pk)
        self.assertEqual(self.units(), (515, 0))
        self._restore("--no-input")
        self.assertEqual(self._all_rows(), before)

    def test_it_asks_first(self):
        self.bring_to(TUESDAY)
        create_purchase({self.chai: 5})
        create_quote(self.berglunds, {self.chai: 5})
        after = self._all_rows()
        refused = self._restore(answer="no")
        self.assertIn("This removes the 4 orders, 1 purchases and 1 quotes of people", refused)
        self.assertIn("Nothing was removed.", refused)
        self.assertEqual(self._all_rows(), after)
        self.assertIn("Northwind is as it came.", self._restore(answer="yes"))
        self.assertFalse(Simulation.objects.exists())


class BackgroundTest(SimulatorTestCase):
    def _check_on(self, day: date) -> date:
        with today_is(day):
            background.check()
        return Simulation.objects.get().simulated_until

    def test_it_only_starts_when_somebody_asked_for_it(self):
        with today_is(TUESDAY):
            background.check()
        self.assertFalse(Simulation.objects.exists())

    def test_every_check_adds_the_days_that_passed(self):
        self.bring_to(THURSDAY)
        self.assertEqual(self._check_on(THURSDAY), THURSDAY)
        self.assertEqual(self._check_on(MONDAY), MONDAY)

    def test_a_day_that_fails_is_logged_and_left_whole_for_the_next_check(self):
        self.bring_to(FRIDAY)
        # Nothing in the data makes a day fail, so the failure has to be put in
        failure = mock.patch("simulation.services.days.orders.place_order", side_effect=RuntimeError)
        with failure, self.assertLogs("simulation.background", logging.ERROR) as logged:
            self.assertEqual(self._check_on(MONDAY), MONDAY - ONE_DAY)
        self.assertIn("The simulator could not catch up", logged.output[0])
        self.assertFalse(Order.objects.filter(shipped_date=MONDAY).exists())
        self.assertEqual(self._check_on(MONDAY), MONDAY)
        self.assertTrue(Order.objects.filter(shipped_date=MONDAY).exists())

    def test_the_server_starts_it(self):
        for server in ("northwind.wsgi", "northwind.asgi"):
            sys.modules.pop(server, None)
            # The thread ends when it would wait for the second check
            no_waiting = mock.patch("simulation.background.sleep", side_effect=SystemExit)
            with self.subTest(server=server), no_waiting, mock.patch("simulation.background.check") as check:
                import_module(server)
                for thread in running_threads():
                    if thread.name == "simulator":
                        thread.join(timeout=10)
                check.assert_called_once_with()


class SimulationPagesTest(SimulatorTestCase):
    def setUp(self):
        self.client.force_login(self.administrator)

    def _save_in_admin(self, **values: object) -> HttpResponse:
        return self.client.post("/admin/simulation/simulation/1/change/", values)

    def test_the_front_page_tells_the_office_about_it(self):
        self.assertNotIn("simulator", read_text(self.client.get("/")))
        self.bring_to(TUESDAY)
        text = (
            "Northwind's own orders end on 6 May 2026, 28 years later than in real life. "
            "From there a simulator carries on, so far until 12 May 2026."
        )
        self.assertIn(text, read_text(self.client.get("/")))
        Simulation.objects.update(is_paused=True)
        self.assertIn(f"{text} It is paused.", read_text(self.client.get("/")))
        self.client.force_login(create_user(roles=()))
        self.assertNotIn("simulator", read_text(self.client.get("/")))

    def test_an_administrator_can_pause_it(self):
        self.bring_to(FRIDAY)
        self._save_in_admin(is_paused="on")
        with self.assertRaisesMessage(CommandError, "The simulator is paused."):
            self.bring_to(TUESDAY)
        with today_is(TUESDAY):
            background.check()
        self.assertEqual(Simulation.objects.get().simulated_until, FRIDAY)
        self._save_in_admin()
        self.assertIn("Simulated 4 days.", self.bring_to(TUESDAY))

    def test_the_admin_changes_nothing_but_the_pause(self):
        self.bring_to(FRIDAY)
        self._save_in_admin(is_paused="on", simulated_until="2026-01-01", years_moved=1)
        simulation = Simulation.objects.get()
        self.assertEqual(
            (simulation.is_paused, simulation.simulated_until, simulation.years_moved), (True, FRIDAY, 28)
        )
        self.assertContains(self.client.get("/admin/simulation/simulation/"), "May 8, 2026")
        for page in ("add/", "1/delete/"):
            with self.subTest(page=page):
                response = self.client.get(f"/admin/simulation/simulation/{page}")
                self.assertEqual(response.status_code, 403)

    def test_a_day_that_passes_while_the_admin_saves_is_not_lost(self):
        self.bring_to(FRIDAY)
        save_form = SimulationAdmin.save_form

        def save_after_another_day(*arguments: object, **more: object) -> Simulation:
            Simulation.objects.update(simulated_until=MONDAY)
            return save_form(*arguments, **more)

        # Two things at the same moment can't be had in one test, so the day is put in between
        with mock.patch.object(SimulationAdmin, "save_form", save_after_another_day):
            self._save_in_admin(is_paused="on")
        simulation = Simulation.objects.get()
        self.assertEqual((simulation.is_paused, simulation.simulated_until), (True, MONDAY))
