"""Search across products, suppliers, customers, employees and orders."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from django.db.models import Model

from .catalogue import get_all_products, get_all_suppliers
from .orders import get_all_orders
from .people import get_all_customers, get_all_employees

# Letters that Unicode doesn't take apart into a plain letter and an accent
PLAIN_LETTERS = str.maketrans({"ø": "o", "æ": "ae", "ß": "ss"})

# The column for order numbers holds five digits at most
ORDER_NUMBER = re.compile(r"#?(\d{1,5})")


@dataclass(frozen=True)
class SearchHits:
    """Everything of one kind that matches."""

    title: str
    icon: str
    hits: list[Model]


def search(text: str, *, include_members_only: bool) -> list[SearchHits]:
    """Everything that contains each word of the text, one entry per kind that has hits."""
    # Accents don't matter, so "cote" finds "Côte de Blaye". PostgreSQL needs an extension for
    # that. These tables have a few hundred rows together, so Python compares them instead.
    words = _plain(text).split()
    if not words:
        return []
    found = [
        SearchHits("Products", "box-seam", _matches(words, get_all_products(), "product_name")),
        SearchHits(
            "Suppliers",
            "truck",
            _matches(words, get_all_suppliers(), "company_name", "contact_name", "city", "country"),
        ),
    ]
    if include_members_only:
        found += [
            SearchHits(
                "Customers",
                "people",
                _matches(
                    words,
                    get_all_customers(),
                    "customer_id", "company_name", "contact_name", "city", "country",
                ),
            ),
            SearchHits(
                "Employees",
                "person-badge",
                _matches(words, get_all_employees(), "first_name", "last_name", "title"),
            ),
            SearchHits("Orders", "receipt", _orders_with_number(text)),
        ]
    return [kind for kind in found if kind.hits]


def _plain(text: str) -> str:
    """The text in small letters and without accents."""
    letters = unicodedata.normalize("NFKD", text.casefold().translate(PLAIN_LETTERS))
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def _matches(words: list[str], rows: Iterable[Model], *fields: str) -> list[Model]:
    def contains_all_words(row: Model) -> bool:
        text = _plain(" ".join(getattr(row, field) or "" for field in fields))
        return all(word in text for word in words)

    return [row for row in rows if contains_all_words(row)]


def _orders_with_number(text: str) -> list[Model]:
    number = ORDER_NUMBER.fullmatch(text.strip())
    return list(get_all_orders().filter(order_id=number[1])) if number else []
