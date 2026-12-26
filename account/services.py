"""Product lists: their products, quantities and what they come to at today's prices."""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db.models import Count, F, QuerySet
from django.db.models.functions import Cast, Least
from django.utils import timezone

from main.models import Product, ProductList, ProductListEntry
from main.services.amounts import PRICE, total

# The most units of one product in a list
MAX_QUANTITY = 9_999


def get_lists(user: User) -> QuerySet[ProductList]:
    """The user's lists with their number of products and total price, newest first."""
    price = Cast("entries__product__unit_price", PRICE)
    lists = ProductList.objects.filter(user=user).annotate(
        products=Count("entries"),
        price=total(price * F("entries__quantity")),
    )
    return lists.order_by("-created_at", "-product_list_id")


def get_entries(product_list: ProductList) -> QuerySet[ProductListEntry]:
    """The products of a list in the order they were added, with supplier and category."""
    return product_list.entries.select_related(
        "product__supplier", "product__category"
    ).order_by("entry_id")


def create_list(user: User, name: str = "") -> ProductList:
    """Start an empty list. Without a name it is called after the date and time."""
    name = name or f"product-list-{timezone.localtime():%Y-%m-%d-%H%M}"
    return ProductList.objects.create(user=user, name=name)


def add_product(product_list: ProductList, product: Product, quantity: int) -> None:
    """Put a product in a list. If it is there already, its quantity goes up, to a limit."""
    ProductListEntry.objects.update_or_create(
        product_list=product_list,
        product=product,
        defaults={"quantity": Least(F("quantity") + quantity, MAX_QUANTITY)},
        create_defaults={"quantity": quantity},
    )


def set_quantities(entries: list[ProductListEntry], quantities: dict[int, int]) -> None:
    """Save new quantities. ``quantities`` goes by product id."""
    for entry in entries:
        entry.quantity = quantities[entry.product_id]
    ProductListEntry.objects.bulk_update(entries, ["quantity"])
