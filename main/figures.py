"""The key figures at the top of a page."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import formats


@dataclass(frozen=True)
class Figure:
    """One number with its label, an optional note under it and a page that shows more."""

    label: str
    value: str
    note: str = ""
    url: str = ""


def sales_figures(sales: dict[str, Any], *, units: bool = False) -> list[Figure]:
    """Revenue and orders, and the units sold or the average order next to them."""
    change = sales.get("change")
    note = "" if change is None else f"{formats.change(change)} on the year before"
    figures = [
        Figure("Revenue", formats.money(sales["revenue"]), note),
        Figure("Orders", formats.count(sales["orders"])),
    ]
    if units:
        figures.append(Figure("Units sold", formats.count(sales["units"])))
    else:
        average = sales["revenue"] / sales["orders"] if sales["orders"] else None
        figures.append(Figure("Average order", formats.money(average)))
    return figures
