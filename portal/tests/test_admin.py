"""Tests for the portal in the admin."""

from __future__ import annotations

from django.contrib.auth.models import User

from main.tests.factories import create_user
from main.tests.page_reader import read_text

from ..models import CustomerAccess
from .base import PortalTestCase
from .factories import create_quote


class PortalAdminTest(PortalTestCase):
    def setUp(self):
        self.client.force_login(create_user("admin", is_staff=True, is_superuser=True))
        self.quote = create_quote(self.alfreds, {self.chai: 5})

    def test_nothing_is_added_or_changed_here(self):
        for row in (self.quote, self.buyer.customer_access):
            pages = f"/admin/portal/{row._meta.model_name}/"
            with self.subTest(pages=pages):
                self.assertContains(self.client.get(pages), "result_list")
                self.assertContains(self.client.get(f"{pages}{row.pk}/change/"), "Alfreds")
                self.assertEqual(self.client.get(f"{pages}add/").status_code, 403)
                self.assertEqual(self.client.post(f"{pages}{row.pk}/change/").status_code, 403)
        self.assertEqual(
            self.client.post(f"/admin/portal/quote/{self.quote.pk}/delete/").status_code, 403
        )

    def test_an_account_can_be_deleted_and_its_quotes_stay(self):
        self.client.post(f"/admin/auth/user/{self.buyer.pk}/delete/", {"post": "yes"})
        self.assertFalse(User.objects.filter(username="buyer").exists())
        self.assertFalse(CustomerAccess.objects.filter(customer=self.alfreds).exists())
        text = read_text(self.client.get(f"/quotes/{self.quote.pk}/"))
        self.assertIn("for Alfreds Requested", text)
        self.assertNotIn("by buyer", text)
