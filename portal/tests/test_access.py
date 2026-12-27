"""Tests for the personal links, and for giving and taking away access to the portal."""

from __future__ import annotations

from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.http import HttpResponse
from django.utils import timezone

from main.tests.factories import PASSWORD, create_user
from main.tests.page_reader import read_links, read_messages, read_table

from ..models import CustomerAccess
from ..services import access
from .base import PortalTestCase


def _link(invitation: CustomerAccess) -> str:
    return f"/portal/join/{access.get_token(invitation)}/"


class LinkTest(PortalTestCase):
    """Someone at Berglunds got a personal link."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.invitation = access.invite(cls.berglunds, invited_by=cls.seller)
        cls.link = _link(cls.invitation)

    def _sign_up(self) -> HttpResponse:
        """Fill in the form behind the link."""
        data = {
            "username": "christina", "email": "christina@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
        }
        return self.client.post(self.link, data, follow=True)

    def _assert_not_valid(self, link: str) -> None:
        for method in ("get", "post"):
            response = getattr(self.client, method)(link)
            self.assertContains(response, "This link doesn't work anymore", status_code=404)

    def test_a_visitor_makes_an_account_that_sees_the_orders_of_the_company(self):
        self.assertContains(self.client.get(self.link), "see the orders of Berglunds")
        response = self._sign_up()

        self.assertRedirects(response, "/portal/")
        self.assertEqual(
            read_messages(response), ["Welcome. From now on you find your orders here."]
        )
        self.assertEqual([row[0] for row in read_table(response)], ["Order", str(self.other_order.pk)])
        account = User.objects.get(username="christina")
        self.assertEqual(account.customer_access, self.invitation)
        self.assertFalse(account.groups.exists())

    def test_someone_who_is_signed_in_uses_that_account(self):
        account = create_user("christina", roles=())
        self.client.force_login(account)
        self.assertContains(self.client.get(self.link), "You are signed in as <strong>christina</strong>")
        self.assertRedirects(self.client.post(self.link), "/portal/")
        self.assertEqual(account.customer_access.customer, self.berglunds)

    def test_signing_in_first_leads_back_to_the_link(self):
        create_user("christina", roles=())
        (sign_in,) = [link for link in read_links(self.client.get(self.link)) if "next=" in link]
        response = self.client.post(sign_in, {"username": "christina", "password": PASSWORD})
        self.assertRedirects(response, self.link)

    def test_a_link_works_once(self):
        self._sign_up()
        self.client.logout()
        self._assert_not_valid(self.link)

    def test_a_link_works_for_a_week(self):
        row = CustomerAccess.objects.filter(pk=self.invitation.pk)
        week = timedelta(days=7)
        row.update(invited_at=timezone.now() - week + timedelta(minutes=1))
        self.assertEqual(self.client.get(self.link).status_code, 200)
        row.update(invited_at=timezone.now() - week)
        self._assert_not_valid(self.link)

    def test_a_link_can_not_be_made_up(self):
        invitation = access.invite(self.alfreds, invited_by=self.seller)
        signature = access.get_token(self.invitation).split(":")[1]
        for token in (f"{invitation.pk}:{signature}", str(invitation.pk), "nonsense"):
            with self.subTest(token=token):
                self._assert_not_valid(f"/portal/join/{token}/")

    def test_accounts_that_already_belong_somewhere(self):
        reasons = [(self.seller, "you work at Northwind"), (self.buyer, "already belongs to Alfreds")]
        for account, reason in reasons:
            with self.subTest(account=account):
                self.client.force_login(account)
                self.assertContains(self.client.get(self.link), reason)
                self.assertContains(self.client.post(self.link), reason)
        self.invitation.refresh_from_db()
        self.assertIsNone(self.invitation.user)

    def test_when_someone_else_is_faster_no_account_is_made(self):
        # Only two requests at the same moment get this far, so the second one is put in
        too_late = mock.patch("portal.services.access.join", side_effect=access.InvitationNotValid)
        with too_late:
            self.assertEqual(self._sign_up().status_code, 404)
        self.assertFalse(User.objects.filter(username="christina").exists())


class CustomerAccessPageTest(PortalTestCase):
    """Where Sales gives access and takes it away."""

    def setUp(self):
        self.client.force_login(self.seller)

    def test_a_new_link_is_there_to_copy(self):
        response = self.client.post("/customers/BERGS/portal/", follow=True)
        self.assertRedirects(response, "/customers/BERGS/portal/")
        invitation = CustomerAccess.objects.get(user=None)
        self.assertEqual((invitation.customer, invitation.invited_by), (self.berglunds, self.seller))
        self.assertContains(response, f'value="http://testserver{_link(invitation)}"')
        self.assertContains(response, "Works until")

        CustomerAccess.objects.filter(user=None).update(invited_at=timezone.now() - timedelta(days=8))
        response = self.client.get("/customers/BERGS/portal/")
        self.assertContains(response, "Expired")
        self.assertNotContains(response, "Works until")

    def test_a_link_that_is_taken_back_stops_working(self):
        invitation = access.invite(self.berglunds, invited_by=self.seller)
        response = self.client.post(f"/customers/BERGS/portal/{invitation.pk}/remove/", follow=True)
        self.assertEqual(read_messages(response), ["The link doesn't work anymore."])
        self.client.logout()
        self.assertEqual(self.client.get(_link(invitation)).status_code, 404)

    def test_an_account_without_access_is_an_ordinary_account_again(self):
        row = self.buyer.customer_access
        response = self.client.post(f"/customers/ALFKI/portal/{row.pk}/remove/", follow=True)
        self.assertEqual(read_messages(response), ["buyer can't see these orders anymore."])
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get("/portal/").status_code, 403)
        self.assertEqual(self.client.get("/account/product-lists/").status_code, 200)

    def test_access_belongs_to_the_customer_in_the_address(self):
        row = self.buyer.customer_access
        response = self.client.post(f"/customers/BERGS/portal/{row.pk}/remove/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(CustomerAccess.objects.filter(pk=row.pk).exists())

    def test_only_sales_finds_the_page(self):
        self.assertIn("/customers/ALFKI/portal/", read_links(self.client.get("/customers/ALFKI/")))
        self.client.force_login(create_user("reader"))
        self.assertNotIn("/customers/ALFKI/portal/", read_links(self.client.get("/customers/ALFKI/")))
        page = "/customers/ALFKI/portal/"
        self.assertEqual(self.client.get(page).status_code, 403)
        remove = f"{page}{self.buyer.customer_access.pk}/remove/"
        self.assertEqual(self.client.post(remove).status_code, 403)
