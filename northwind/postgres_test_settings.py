"""
Settings for running the tests on PostgreSQL.

The Northwind tables come from ``northwind_tables.sql``, which describes the real database, and
the rest from the project's own migrations. A model that doesn't fit the real tables fails here.

The connection comes from PostgreSQL's own variables: PGHOST, PGPORT, PGUSER and PGPASSWORD, or
your password file. Django creates a database called ``test_northwind`` and removes it again.
"""

import os

from .test_settings import *  # noqa: F401, F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "northwind",
        "USER": os.environ.get("PGUSER", "postgres"),
    }
}

TEST_RUNNER = "northwind.test_runner.NorthwindTablesTestRunner"

MIGRATION_MODULES = {}
