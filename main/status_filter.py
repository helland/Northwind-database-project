"""The buttons above a list that narrow it down to the rows with one status."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from django.db.models import Q, QuerySet
from django.http import HttpRequest


@dataclass(frozen=True)
class StatusButton:
    """One button: its ``status`` in the address, its title and how many rows it shows."""

    status: str
    title: str
    number: int
    is_chosen: bool


def filter_by_status(
    request: HttpRequest,
    rows: QuerySet,
    statuses: Mapping[str, tuple[str, Q]],
    numbers: Mapping[str, int],
) -> tuple[QuerySet, list[StatusButton]]:
    """The rows with the status in the address, and the buttons to choose another one."""
    # ``statuses`` has a title and a condition for each status, and ``numbers`` how many rows there
    # are of each and of ``all``
    chosen = request.GET.get("status", "")
    if chosen in statuses:
        rows = rows.filter(statuses[chosen][1])
    else:
        chosen = ""
    buttons = [StatusButton("", "All", numbers["all"], not chosen)]
    for status, (title, _) in statuses.items():
        buttons.append(StatusButton(status, title, numbers[status], status == chosen))
    return rows, buttons
