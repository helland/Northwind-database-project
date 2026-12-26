"""The tables of the statistics pages, on screen and as CSV files."""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import TextChoices
from django.http import HttpResponse
from django.urls import reverse

from . import formats
from .fields import to_cents

# A spreadsheet runs text that starts with one of these as a formula
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class Column:
    """
    One column: its title, the key of its value in a row and how to show that value.

    ``page`` is the name of the address behind the value, and ``page_id`` the key of the id in it.
    """

    title: str
    key: str
    show: Callable[[Any], str] = formats.text
    page: str = ""
    page_id: str = ""

    @property
    def is_number(self) -> bool:
        return self.show not in (formats.text, formats.month, formats.status)


@dataclass(frozen=True)
class Cell:
    """
    One value as the page shows it.

    ``sort_key`` is what the browser sorts the column by, and ``colour`` makes it a badge.
    """

    text: str
    sort_key: str
    is_number: bool
    url: str
    colour: str


@dataclass(frozen=True)
class Table:
    """Rows of values with a description of their columns."""

    columns: tuple[Column, ...]
    rows: list[dict[str, Any]]

    def cells(self) -> Iterable[list[Cell]]:
        """The rows as the page shows them."""
        for row in self.rows:
            yield [self._cell(column, row) for column in self.columns]

    @staticmethod
    def _cell(column: Column, row: dict[str, Any]) -> Cell:
        value = row.get(column.key)
        page_id = row.get(column.page_id)
        return Cell(
            text=column.show(value),
            sort_key="" if value is None else str(value),
            is_number=column.is_number,
            url=reverse(column.page, args=[page_id]) if page_id is not None else "",
            colour=formats.STATUS_COLOURS[value] if column.show is formats.status else "",
        )

    def to_csv(self, name: str) -> HttpResponse:
        """The table as a file to download. The first bytes tell Excel that the text is UTF-8."""
        response = HttpResponse(
            "\ufeff",
            content_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
        )
        writer = csv.writer(response)
        writer.writerow(column.title for column in self.columns)
        for row in self.rows:
            writer.writerow(_csv_value(row.get(column.key)) for column in self.columns)
        return response


def _csv_value(value: Any) -> Any:
    if isinstance(value, (Decimal, float)):
        return str(to_cents(Decimal(value)))
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, TextChoices):
        return value.label
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return f"'{value}"
    return value
