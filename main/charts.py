"""What the charts on the statistics pages draw. ``static/charts.js`` does the drawing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from . import formats

MAX_BARS = 15

BAR_HEIGHT_PX = 28
BAR_PAIR_HEIGHT_PX = 44
AXIS_HEIGHT_PX = 40
LEGEND_HEIGHT_PX = 32
LINE_HEIGHT_PX = 320


@dataclass(frozen=True)
class Chart:
    """
    One chart: which key of a row is the name and which the value.

    ``unit`` tells the browser how to write the values: money or days. A line has one row per
    month, bars have one row per name.
    """

    title: str
    name: str
    value: str = "revenue"
    series: str = "Revenue"
    unit: str = "money"
    is_line: bool = False
    show_name: Callable[[Any], str] = formats.text

    def draw(self, rows: list[dict[str, Any]], *, with_year_before: bool = False) -> dict[str, Any]:
        """Everything the browser needs to draw these rows."""
        shown = self._with_gaps(rows) if self.is_line else rows[:MAX_BARS]
        series = [{"name": self.series, "values": self._values(shown, self.value)}]
        if with_year_before:
            before = self._values(shown, f"{self.value}_before")
            series.append({"name": "Year before", "values": before})
        title = self.title
        if len(shown) < len(rows):
            title = f"{title}, top {MAX_BARS} of {len(rows)}"
        return {
            "title": title,
            "unit": self.unit,
            "isLine": self.is_line,
            "names": [self.show_name(row.get(self.name)) for row in shown],
            "series": series,
            "height": self._height(len(shown), with_year_before),
        }

    def _with_gaps(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The rows with an empty one wherever months are missing, so that the line stops there."""
        shown: list[dict[str, Any]] = []
        for row in rows:
            if shown and row[self.name] != _next_month(shown[-1][self.name]):
                shown.append({})
            shown.append(row)
        return shown

    @staticmethod
    def _values(rows: list[dict[str, Any]], key: str) -> list[float | None]:
        values = (row.get(key) for row in rows)
        return [None if value is None else float(value) for value in values]

    def _height(self, bars: int, with_year_before: bool) -> int:
        if self.is_line:
            return LINE_HEIGHT_PX
        if with_year_before:
            return bars * BAR_PAIR_HEIGHT_PX + AXIS_HEIGHT_PX + LEGEND_HEIGHT_PX
        return bars * BAR_HEIGHT_PX + AXIS_HEIGHT_PX


def _next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)
