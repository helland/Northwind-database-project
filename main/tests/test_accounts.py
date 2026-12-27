"""Tests for signing up, signing in, the limit on wrong passwords and changing a password."""

from __future__ import annotations

import time
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import HttpResponse
from django.test import TestCase, override_settings

from ..sign_in_limit import MAX_ATTEMPTS, WINDOW_SECONDS
from .factories import PASSWORD, create_user

WRONG_NAME_OR_PASSWORD = "Please enter a correct username and password."
TOO_MANY_ATTEMPTS = "Too many wrong passwords. Try again in 5 minutes."


class SignUpTest(TestCase):
    NEW_USER = {
        "username": "newuser",
        "email": "new@example.com",
        "password1": "str0ngP@ss!",
        "password2": "str0ngP@ss!",
    }

    def test_a_new_member_is_signed_in_right_away(self):
        response = self.client.post("/sign-up/", self.NEW_USER, follow=True)
        self.assertRedirects(response, "/")
        self.assertContains(response, "Welcome back, <strong>newuser</strong>")
        self.assertContains(response, "An administrator can")
        user = User.objects.get()
        self.assertEqual((user.username, user.email), ("newuser", "new@example.com"))
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_a_mistake_is_explained_and_nobody_is_added(self):
        create_user("taken")
        mistakes = [
            ({"email": ""}, "This field is required."),
            ({"password2": "different"}, "The two password fields didn’t match."),
            ({"password1": "short1", "password2": "short1"}, "This password is too short."),
            ({"username": "taken"}, "A user with that username already exists."),
        ]
        for values, explanation in mistakes:
            with self.subTest(values=values):
                self.assertContains(self.client.post("/sign-up/", self.NEW_USER | values), explanation)
        self.assertEqual(User.objects.count(), 1)

    def test_a_member_who_is_signed_in_goes_to_the_front_page(self):
        self.client.force_login(create_user())
        self.assertRedirects(self.client.get("/sign-up/"), "/")
        self.assertRedirects(self.client.get("/login/"), "/")


class SignInTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = create_user()

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _sign_in(
        self, password: str = PASSWORD, *, username: str = "testuser", page: str = "/login/",
        go_to: str = "", **headers: str,
    ) -> HttpResponse:
        data = {"username": username, "password": password, "next": go_to}
        return self.client.post(page, data, **headers)

    def _use_up_all_attempts(self, **options: str) -> None:
        for _ in range(MAX_ATTEMPTS):
            self.assertContains(self._sign_in("wrong", **options), "Please enter")


class SignInTest(SignInTestCase):
    def test_signing_in_leads_to_the_page_the_visitor_came_for(self):
        response = self.client.get("/orders/?status=open")
        self.assertRedirects(response, "/login/?next=/orders/%3Fstatus%3Dopen")
        self.assertContains(
            self.client.get(response.url),
            '<input type="hidden" name="next" value="/orders/?status=open">',
            html=True,
        )
        self.assertRedirects(self._sign_in(go_to="/orders/?status=open"), "/orders/?status=open")

    def test_signing_in_never_leads_to_another_site(self):
        for address in ("https://example.com/", "//example.com/", ""):
            with self.subTest(address=address):
                self.assertRedirects(self._sign_in(go_to=address), "/")
                self.client.logout()

    def test_a_wrong_password(self):
        self.assertContains(self._sign_in("wrong"), WRONG_NAME_OR_PASSWORD)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_signing_out(self):
        self.client.force_login(self.user)
        response = self.client.post("/logout/", follow=True)
        self.assertRedirects(response, "/")
        self.assertContains(response, "Sign in")


class SignInLimitTest(SignInTestCase):
    def test_even_the_right_password_is_refused_after_too_many_wrong_ones(self):
        self._use_up_all_attempts()
        self.assertContains(self._sign_in(), TOO_MANY_ATTEMPTS)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_the_limit_is_over_after_a_while(self):
        self._use_up_all_attempts()
        later = time.time() + WINDOW_SECONDS + 1
        with mock.patch("time.time", return_value=later):
            self.assertRedirects(self._sign_in(), "/")

    def test_the_right_password_starts_the_count_again(self):
        for _ in range(2):
            for _ in range(MAX_ATTEMPTS - 1):
                self._sign_in("wrong")
            self.assertRedirects(self._sign_in(), "/")
            self.client.logout()

    def test_other_names_and_addresses_are_not_affected(self):
        create_user("someone")
        self._use_up_all_attempts()
        self.assertRedirects(self._sign_in(username="someone"), "/")
        self.client.logout()
        self.assertRedirects(self._sign_in(REMOTE_ADDR="10.0.0.2"), "/")

    def test_an_empty_form_does_not_count(self):
        for _ in range(MAX_ATTEMPTS + 1):
            self.assertContains(self._sign_in(""), "This field is required.")
        self.assertRedirects(self._sign_in(), "/")

    def test_a_made_up_proxy_header_does_not_get_around_it(self):
        for number in range(MAX_ATTEMPTS):
            self._sign_in("wrong", HTTP_X_FORWARDED_FOR=f"10.0.0.{number}")
        self.assertContains(self._sign_in(HTTP_X_FORWARDED_FOR="10.0.0.99"), TOO_MANY_ATTEMPTS)

    @override_settings(BEHIND_PROXY=True)
    def test_behind_your_own_proxy_the_last_address_counts(self):
        self._use_up_all_attempts(HTTP_X_FORWARDED_FOR="made up, 10.0.0.1")
        response = self._sign_in(HTTP_X_FORWARDED_FOR="something else, 10.0.0.1")
        self.assertContains(response, TOO_MANY_ATTEMPTS)
        self.assertRedirects(self._sign_in(HTTP_X_FORWARDED_FOR="made up, 10.0.0.2"), "/")

    def test_the_admin_has_the_same_limit(self):
        create_user("admin", is_staff=True)
        self._use_up_all_attempts(username="admin", page="/admin/login/")
        response = self._sign_in(username="admin", page="/admin/login/")
        self.assertContains(response, TOO_MANY_ATTEMPTS)


class ChangePasswordTest(SignInTestCase):
    NEW_PASSWORD = "an0therP@ss!"

    def _change(self, old_password: str) -> HttpResponse:
        return self.client.post(
            "/password-change/",
            {
                "old_password": old_password,
                "new_password1": self.NEW_PASSWORD,
                "new_password2": self.NEW_PASSWORD,
            },
            follow=True,
        )

    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_the_new_password_works_from_then_on(self):
        response = self._change(PASSWORD)
        self.assertRedirects(response, "/")
        self.assertContains(response, "Your password is changed.")
        self.client.logout()
        self.assertContains(self._sign_in(PASSWORD), WRONG_NAME_OR_PASSWORD)
        self.assertRedirects(self._sign_in(self.NEW_PASSWORD), "/")

    def test_it_takes_the_old_password(self):
        self.assertContains(self._change("wrong"), "Your old password was entered incorrectly.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_the_page_belongs_to_the_site_and_not_to_the_admin(self):
        response = self.client.get("/password-change/")
        self.assertContains(response, "<title>Change password - Northwind</title>")
