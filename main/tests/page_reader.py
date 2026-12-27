"""Reads a page, so that a test can compare what a visitor sees, follow links and send forms."""

from __future__ import annotations

from html.parser import HTMLParser

from django.http import HttpResponse

Rows = list[list[str]]


def read_tables(response: HttpResponse) -> list[Rows]:
    """The text in every table on the page, row by row, headers first."""
    return _read(response).tables


def read_table(response: HttpResponse) -> Rows:
    """The text in the only table on the page."""
    (rows,) = read_tables(response)
    return rows


def read_links(response: HttpResponse) -> list[str]:
    """Where the links on the page lead."""
    return _read(response).links


def read_fields(response: HttpResponse) -> dict[str, str]:
    """What the inputs on the page hold and what its buttons would send, by name."""
    return _read(response).fields


def read_text(response: HttpResponse) -> str:
    """All text on the page, with single spaces."""
    return " ".join("".join(_read(response).text).split())


def read_messages(response: HttpResponse) -> list[str]:
    """What the site says above the page after someone did something."""
    return [str(message) for message in response.context["messages"]]


def read_files(response: HttpResponse) -> list[str]:
    """The scripts, style sheets and icons the page loads."""
    return _read(response).files


def _read(response: HttpResponse) -> _PageReader:
    reader = _PageReader()
    reader.feed(response.content.decode())
    return reader


class _PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[Rows] = []
        self.links: list[str] = []
        self.files: list[str] = []
        self.fields: dict[str, str] = {}
        self.text: list[str] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tables.append([])
        elif tag == "tr":
            self.tables[-1].append([])
        elif tag in ("td", "th"):
            self._cell = []
        elif tag == "a":
            self.links.append(dict(attrs)["href"] or "")
        elif tag in ("input", "button") and "name" in dict(attrs):
            self.fields[dict(attrs)["name"]] = dict(attrs).get("value") or ""
        elif tag == "link":
            self.files.append(dict(attrs)["href"] or "")
        elif tag == "script" and "src" in dict(attrs):
            self.files.append(dict(attrs)["src"] or "")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self.tables[-1][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None

    def handle_data(self, data: str) -> None:
        self.text.append(data)
        if self._cell is not None:
            self._cell.append(data)
