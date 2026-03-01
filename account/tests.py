"""
Tests for the account application.

Run with::

    python manage.py test account --settings=northwind.test_settings -v2
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from main.models import (
    Category,
    Product,
    ProductList,
    ProductListEntry,
    Supplier,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _create_user(username="testuser", password="testpass123") -> User:
    return User.objects.create_user(username=username, password=password)


def _create_product(**kwargs) -> Product:
    supplier = Supplier.objects.create(
        supplier_id=kwargs.pop("supplier_id", 1),
        company_name="Supplier",
    )
    category = Category.objects.create(
        category_id=kwargs.pop("category_id", 1),
        category_name="Category",
    )
    defaults = {
        "product_id": 1,
        "product_name": "Test Product",
        "supplier": supplier,
        "category": category,
        "unit_price": Decimal("9.99"),
        "units_in_stock": 50,
    }
    defaults.update(kwargs)
    return Product.objects.create(**defaults)


# ---------------------------------------------------------------------------
# URL tests
# ---------------------------------------------------------------------------


class AccountURLTest(TestCase):
    def test_product_lists_url(self):
        url = reverse("product-lists")
        self.assertEqual(url, "/account/product-lists/")

    def test_product_list_detail_url(self):
        url = reverse("product-list-details", args=[1])
        self.assertEqual(url, "/account/product-lists/list-details/1/")


# ---------------------------------------------------------------------------
# View tests
# ---------------------------------------------------------------------------


class MyProductListsViewTest(TestCase):
    def test_anonymous_redirects(self):
        response = self.client.get(reverse("product-lists"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response.url)

    def test_authenticated_empty(self):
        user = _create_user()
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("product-lists"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "account/product_lists.html")

    def test_authenticated_with_lists(self):
        user = _create_user()
        ProductList.objects.create(user=user, name="List 1")
        ProductList.objects.create(user=user, name="List 2")
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("product-lists"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["product_lists"]), 2)

    def test_only_own_lists(self):
        user1 = _create_user(username="user1", password="pass123")
        user2 = _create_user(username="user2", password="pass123")
        ProductList.objects.create(user=user1, name="User1 List")
        ProductList.objects.create(user=user2, name="User2 List")
        self.client.login(username="user1", password="pass123")
        response = self.client.get(reverse("product-lists"))
        self.assertEqual(len(response.context["product_lists"]), 1)


class ViewProductListTest(TestCase):
    def setUp(self):
        self.user = _create_user()
        self.product = _create_product()
        self.product_list = ProductList.objects.create(
            user=self.user, name="My List"
        )
        ProductListEntry.objects.create(
            product_list=self.product_list, product=self.product
        )
        self.client.login(username="testuser", password="testpass123")

    def test_get(self):
        url = reverse("product-list-details", args=[self.product_list.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "account/product_list_detail.html")
        self.assertEqual(len(response.context["products"]), 1)
        self.assertEqual(
            response.context["products"][0]["product_name"], "Test Product"
        )

    def test_other_user_cannot_view(self):
        _create_user(username="other", password="pass123")
        self.client.login(username="other", password="pass123")
        url = reverse("product-list-details", args=[self.product_list.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_anonymous_redirects(self):
        self.client.logout()
        url = reverse("product-list-details", args=[self.product_list.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
