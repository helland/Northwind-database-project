"""Keeps the simulator up to date while the site runs."""

from __future__ import annotations

import logging
from threading import Thread
from time import sleep

from django.db import connection

from .services.days import catch_up

logger = logging.getLogger(__name__)

SECONDS_BETWEEN_CHECKS = 60


def start() -> None:
    """Catch up now and then every minute, on a thread that ends together with the server."""
    Thread(target=_run, name="simulator", daemon=True).start()


def _run() -> None:
    while True:
        check()
        connection.close()
        sleep(SECONDS_BETWEEN_CHECKS)


def check() -> None:
    """Simulate the days that are missing. A failure is logged, and the next check tries again."""
    try:
        days = catch_up()
        if days:
            logger.info("Simulated %s days", days)
    except Exception:
        logger.exception("The simulator could not catch up")
