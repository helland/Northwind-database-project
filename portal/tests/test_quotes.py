"""Tests for the quotes: a customer asks, Sales answers and the customer decides."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone

from main.models import Order, Origin, Product
from main.services import orders
from main.tests.factories import create_user
from main.tests.page_reader import (
    read_fields,
    read_links,
    read_messages,
    read_table,
    read_tables,
    read_text,
)

from ..models import Quote, QuoteStatus
from ..services import quotes
from .base import PortalTestCase
from .factories import create_quote, make_offer


class QuoteTestCase(PortalTestCase):
    """Alfreds asked for 10 Chai and 5 Syrup."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.quote = create_quote(cls.alfreds, {cls.chai: 10, cls.syrup: 5}, message="For the summer.")

    def assert_status(self, status: QuoteStatus) -> None:
        self.quote.refresh_from_db()
        self.assertEqual(self.quote.current_status, status)

    def make_offer(self, **values: object) -> None:
        """An offer with 10% off the Chai. It comes to $224.50."""
        discounts = {self.chai.pk: Decimal("0.10"), self.syrup.pk: Decimal(0)}
        make_offer(self.quote, self.seller, **{"discounts": discounts} | values)

    def let_it_expire(self) -> None:
        yesterday = timezone.localdate() - timedelta(days=1)
        Quote.objects.filter(pk=self.quote.pk).update(valid_until=yesterday)


class AskTest(QuoteTestCase):
    def setUp(self):
        self.client.force_login(self.buyer)

    def test_a_customer_asks_for_a_price(self):
        data = {
            "message": "When can we get this?",
            "lines-TOTAL_FORMS": 2, "lines-INITIAL_FORMS": 0,
            "lines-0-product": self.chai.pk, "lines-0-quantity": 100,
        }
        response = self.client.post("/portal/quotes/new/", data, follow=True)
        quote = Quote.objects.latest("pk")
        self.assertRedirects(response, f"/portal/quotes/{quote.pk}/")
        self.assertEqual(
            (quote.customer, quote.requested_by, quote.status),
            (self.alfreds, self.buyer, QuoteStatus.REQUESTED),
        )
        self.assertEqual(
            read_table(response), [["Product", "Quantity", "List price"], ["Chai", "100", "$18.00"]]
        )
        self.assertContains(response, "When can we get this?")
        self.assertContains(response, "Northwind hasn't answered yet.", html=True)

    def test_a_question_without_products(self):
        data = {"message": "Hello?", "lines-TOTAL_FORMS": 1, "lines-INITIAL_FORMS": 0}
        response = self.client.post("/portal/quotes/new/", data)
        self.assertContains(response, "Choose at least one product.")
        self.assertEqual(Quote.objects.count(), 1)

    def test_the_list_has_the_customers_own_quotes(self):
        create_quote(self.berglunds, {self.chai: 1})
        offered = create_quote(self.alfreds, {self.syrup: 2})
        make_offer(offered, self.seller)
        today = timezone.localdate()
        self.assertEqual(
            read_table(self.client.get("/portal/quotes/")),
            [
                ["Quote", "Asked", "Products", "Units", "Valid until", "Status", "To pay"],
                [
                    str(offered.pk), today.isoformat(), "Syrup", "2",
                    (today + timedelta(days=14)).isoformat(), "Offered", "$32.50",
                ],
                [str(self.quote.pk), today.isoformat(), "Chai, Syrup", "15", "-", "Requested", "-"],
            ],
        )

    def test_a_quote_of_another_customer_is_not_there(self):
        self.make_offer()
        self.client.force_login(self.other_buyer)
        address = f"/portal/quotes/{self.quote.pk}/"
        answers = {
            "look": self.client.get(address),
            "accept": self.client.post(f"{address}accept/", {"to_pay": "224.50", "required_date": "2030-01-01"}),
            "decline": self.client.post(f"{address}decline/"),
        }
        for action, response in answers.items():
            with self.subTest(action=action):
                self.assertEqual(response.status_code, 404)
        self.assert_status(QuoteStatus.OFFERED)
        self.assertContains(self.client.get("/portal/quotes/"), "Do you need a lot of something?")


class AnswerTest(QuoteTestCase):
    """Sales makes an offer or refuses."""

    def setUp(self):
        self.client.force_login(self.seller)
        self.page = f"/quotes/{self.quote.pk}/"

    def _offer(self, **values: object) -> HttpResponse:
        data = {
            f"discount-{self.chai.pk}": "0.10",
            f"discount-{self.syrup.pk}": "0",
            "shipper": self.speedy.pk,
            "freight": "12.50",
            "valid_until": timezone.localdate(),
            "answer": "Thank you for asking.",
        }
        return self.client.post(f"{self.page}offer/", data | values, follow=True)

    def _refuse(self, reason: str = "We have too few.") -> HttpResponse:
        return self.client.post(f"{self.page}refuse/", {"reason": reason}, follow=True)

    def test_an_offer_at_todays_prices(self):
        response = self._offer()
        self.assertRedirects(response, self.page)
        self.assertEqual(read_messages(response), ["The customer can see the offer."])
        self.assertIn("Answered by seller", read_text(response))

        self.client.force_login(self.buyer)
        response = self.client.get(f"/portal/quotes/{self.quote.pk}/")
        self.assertEqual(
            read_table(response),
            [
                ["Product", "Quantity", "Unit price", "Discount", "Amount"],
                ["Chai", "10", "$18.00", "10%", "$162.00"],
                ["Syrup", "5", "$10.00", "-", "$50.00"],
                ["Order value", "$212.00"],
                ["Freight", "$12.50"],
                ["To pay", "$224.50"],
            ],
        )
        self.assertContains(response, "Thank you for asking.")
        self.assertContains(response, "Speedy Express")
        self.assertNotContains(response, "seller")

    def test_the_form_starts_with_the_usual_shipper_and_freight(self):
        response = self.client.get(self.page)
        self.assertContains(response, "selected>United Package, about $1.00 per unit</option>")
        self.assertEqual(read_fields(response)["freight"], "15.00")

    def test_the_form_starts_with_the_earlier_offer(self):
        self._offer()
        response = self.client.get(self.page)
        self.assertContains(response, "selected>Speedy Express, about $0.50 per unit</option>")
        self.assertContains(response, '<option value="0.10" selected>10%</option>', html=True)
        fields = read_fields(response)
        self.assertEqual(
            (fields["freight"], fields["valid_until"]), ("12.50", timezone.localdate().isoformat())
        )

    def test_the_form_starts_with_a_new_last_day_when_the_offer_has_expired(self):
        self._offer()
        self.let_it_expire()
        fields = read_fields(self.client.get(self.page))
        in_two_weeks = timezone.localdate() + timedelta(weeks=2)
        self.assertEqual((fields["freight"], fields["valid_until"]), ("12.50", in_two_weeks.isoformat()))

    def test_what_is_not_for_sale_anymore_can_not_be_offered(self):
        for change in ({"discontinued": 1}, {"unit_price": None}):
            with self.subTest(change=change):
                Product.objects.filter(pk=self.chai.pk).update(
                    **{"discontinued": 0, "unit_price": Decimal("18.00")} | change
                )
                self.assertEqual(
                    read_messages(self._offer()),
                    ["Not for sale anymore: Chai. The offer was not sent."],
                )
                self.assert_status(QuoteStatus.REQUESTED)

    def test_no_offer_with_a_reason(self):
        self.assertContains(self._refuse(reason=""), "This field is required.")
        self.assert_status(QuoteStatus.REQUESTED)
        self.assertEqual(read_messages(self._refuse()), ["The customer can see your answer."])
        self.assert_status(QuoteStatus.REFUSED)
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(f"/portal/quotes/{self.quote.pk}/"), "We have too few.")

    def test_the_answer_can_change_until_the_customer_decides(self):
        self._refuse()
        self._offer()
        self.assert_status(QuoteStatus.OFFERED)
        self._offer(freight="0")
        self.assertEqual(self.quote.lines.get(product=self.chai).discount, Decimal("0.10"))
        self._refuse()
        self.assert_status(QuoteStatus.REFUSED)
        self.assertContains(self.client.get(self.page), "We have too few.")
        self.assertEqual(len(read_tables(self.client.get(self.page))), 1)

        quotes.decline(self.quote.pk)
        for answer in (self._offer(), self._refuse()):
            self.assertEqual(read_messages(answer), ["The customer closed this quote just now."])
        self.assert_status(QuoteStatus.DECLINED)

    def test_an_offer_can_not_end_in_the_past(self):
        response = self._offer(valid_until=timezone.localdate() - timedelta(days=1))
        self.assertContains(response, "This date has already passed.")
        self.assert_status(QuoteStatus.REQUESTED)

    def test_the_office_still_sees_what_a_customer_asked_for_and_took_back(self):
        quotes.decline(self.quote.pk)
        response = self.client.get(self.page)
        self.assertContains(response, "The customer closed this quote.", html=True)
        self.assertEqual(
            read_table(response),
            [["Product", "Quantity", "List price"], ["Chai", "10", "$18.00"], ["Syrup", "5", "$10.00"]],
        )

    def test_the_rest_of_the_office_can_only_look(self):
        self.client.force_login(create_user("reader"))
        response = self.client.get(self.page)
        self.assertContains(response, "For the summer.")
        self.assertNotContains(response, "Send offer")
        self.assertEqual(read_table(response)[1:], [["Chai", "10", "$18.00"], ["Syrup", "5", "$10.00"]])
        self.assertEqual(self._offer().status_code, 403)
        self.assertEqual(self._refuse().status_code, 403)

    def test_the_buttons_above_the_list_filter_and_count(self):
        row = {"requested": self.quote}
        for status in ("offered", "expired", "accepted"):
            row[status] = create_quote(self.alfreds, {self.chai: 1})
            make_offer(row[status], self.seller)
        self.quote = row["expired"]
        self.let_it_expire()
        quotes.accept(
            row["accepted"].pk, accepted_by=self.buyer,
            to_pay=row["accepted"].to_pay, required_date=timezone.localdate(),
        )

        buttons = [
            ("", "All (4)", ["accepted", "expired", "offered", "requested"]),
            ("to_answer", "To answer (1)", ["requested"]),
            ("offered", "Offered (1)", ["offered"]),
            ("expired", "Expired (1)", ["expired"]),
            ("accepted", "Accepted (1)", ["accepted"]),
        ]
        for status, title, shown in buttons:
            with self.subTest(status=status):
                response = self.client.get("/quotes/", {"status": status})
                self.assertContains(response, title)
                self.assertEqual(
                    [line[0] for line in read_table(response)[1:]], [str(row[name].pk) for name in shown]
                )

    def test_the_office_finds_the_quotes(self):
        figures = {figure.label: figure for figure in self.client.get("/").context["figures"]}
        self.assertEqual(figures["Quotes to answer"].value, "1")
        self.assertIn(self.page, read_links(self.client.get(figures["Quotes to answer"].url)))
        self.assertIn(self.page, read_links(self.client.get("/customers/ALFKI/")))
        self.assertNotIn(self.page, read_links(self.client.get("/customers/BERGS/")))


class DecideTest(QuoteTestCase):
    """The customer has an offer of $224.50."""

    def setUp(self):
        self.make_offer()
        self.client.force_login(self.buyer)
        self.page = f"/portal/quotes/{self.quote.pk}/"

    def _accept(self, **values: object) -> HttpResponse:
        data = {"to_pay": "224.50", "required_date": timezone.localdate() + timedelta(days=7)}
        return self.client.post(f"{self.page}accept/", data | values, follow=True)

    def _buttons(self) -> set[str]:
        page = self.client.get(self.page).content.decode()
        return {action for action in ("accept", "decline") if f"{self.page}{action}/" in page}

    def test_an_accepted_offer_becomes_an_order_at_the_offered_prices(self):
        Product.objects.update(unit_price=Decimal("99.00"))
        offer = read_table(self.client.get(self.page))
        self.assertEqual(offer[-1], ["To pay", "$224.50"])
        self.assertEqual(read_fields(self.client.get(self.page))["to_pay"], "224.50")
        response = self._accept()

        order = Order.objects.latest("pk")
        self.assertRedirects(response, f"/portal/orders/{order.pk}/")
        self.assertEqual(read_messages(response), [f"Thank you. Order {order.pk} is placed."])
        self.assertEqual(read_table(response), offer)
        self.assertEqual(
            (order.customer, order.employee, order.ship_via, order.required_date),
            (self.alfreds, self.nancy, self.speedy, timezone.localdate() + timedelta(days=7)),
        )
        self.assertEqual(
            (order.placement.origin, order.placement.placed_by), (Origin.PORTAL, self.buyer)
        )
        self.assertEqual(self.stock(), {"Chai": 29, "Syrup": 8})
        self.assert_status(QuoteStatus.ACCEPTED)
        self.assertIn(f"/portal/orders/{order.pk}/", read_links(self.client.get(self.page)))
        self.client.force_login(self.seller)
        self.assertIn(f"/orders/{order.pk}/", read_links(self.client.get(f"/quotes/{self.quote.pk}/")))

    def test_an_offer_holds_when_northwind_stops_selling_a_product(self):
        Product.objects.filter(pk=self.chai.pk).update(discontinued=1)
        self._accept()
        self.assert_status(QuoteStatus.ACCEPTED)
        self.chai.refresh_from_db()
        self.assertEqual(self.chai.units_in_stock, 29)

    def test_the_quote_remembers_an_order_that_is_cancelled(self):
        self._accept()
        order = Order.objects.latest("pk")
        orders.cancel_order(order.pk, cancelled_by=self.seller)
        self.assertIn(f"It was order {order.pk}, which is cancelled.", read_text(self.client.get(self.page)))
        self.client.force_login(self.seller)
        response = self.client.get(f"/quotes/{self.quote.pk}/")
        self.assertIn(f"It was order {order.pk}, which is cancelled.", read_text(response))

    def test_nothing_is_ordered_when_the_offer_is_not_the_one_on_the_page(self):
        changes = {
            "changed": lambda: self.make_offer(freight=Decimal("20.00")),
            "expired": self.let_it_expire,
            "refused": lambda: quotes.refuse(self.quote.pk, answered_by=self.seller, answer="Sorry."),
            "asked again": lambda: Quote.objects.update(status=QuoteStatus.REQUESTED),
        }
        for change, make_it in changes.items():
            with self.subTest(change=change):
                self.make_offer()
                make_it()
                response = self._accept()
                self.assertRedirects(response, self.page)
                self.assertEqual(
                    read_messages(response),
                    ["This offer has changed or expired just now. Nothing is ordered."],
                )
        self.assertEqual(Order.objects.count(), 2)

    def test_an_offer_for_more_than_there_is_stays_open(self):
        Product.objects.filter(pk=self.chai.pk).update(units_in_stock=9)
        self.assertEqual(
            read_messages(self._accept()),
            ["Only 9 of Chai are in stock. Nothing is ordered yet. Try again later or ask your contact."],
        )
        self.assert_status(QuoteStatus.OFFERED)
        self.assertEqual(self.stock(), {"Chai": 9, "Syrup": 13})
        self.assertEqual(Order.objects.count(), 2)

    def test_an_order_needs_a_date_that_can_still_be_met(self):
        response = self._accept(required_date=timezone.localdate() - timedelta(days=1))
        self.assertContains(response, "This date has already passed.")
        self.assert_status(QuoteStatus.OFFERED)

    def test_a_decision_is_final(self):
        self.assertEqual(self._buttons(), {"accept", "decline"})
        response = self.client.post(f"{self.page}decline/", follow=True)
        self.assertEqual(
            read_messages(response), ["Northwind can see that you don't need this quote."]
        )
        self.assert_status(QuoteStatus.DECLINED)
        self.assertEqual(self._buttons(), set())
        response = self.client.post(f"{self.page}decline/", follow=True)
        self.assertEqual(read_messages(response), ["This quote was closed already."])
        self._accept()
        self.assertEqual(Order.objects.count(), 2)

    def test_what_a_customer_can_do_depends_on_the_answer(self):
        self.let_it_expire()
        self.assertContains(self.client.get(self.page), "This offer has expired.")
        self.assertEqual(self._buttons(), {"decline"})
        quotes.refuse(self.quote.pk, answered_by=self.seller, answer="Sorry.")
        self.assertEqual(self._buttons(), set())
        Quote.objects.update(status=QuoteStatus.REQUESTED)
        self.assertEqual(self._buttons(), {"decline"})

    def test_a_link_can_not_decide(self):
        for action in ("accept", "decline"):
            with self.subTest(action=action):
                self.assertEqual(self.client.get(f"{self.page}{action}/").status_code, 405)
