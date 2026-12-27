"""The clock for tests in which days pass."""

from __future__ import annotations

from contextlib import AbstractContextManager
from datetime import UTC, date, datetime, time
from unittest import mock


def today_is(day: date) -> AbstractContextManager[object]:
    """Make it noon on this day."""
    noon = datetime.combine(day, time(12), tzinfo=UTC)
    return mock.patch("django.utils.timezone.now", return_value=noon)
