"""
Custom test runners.

Django doesn't create tables for unmanaged models, so each runner has its own way of getting
Northwind's tables into the test database.
"""

from pathlib import Path

from django.apps import apps
from django.db import connections
from django.db.models.signals import pre_migrate
from django.test.runner import DiscoverRunner

NORTHWIND_TABLES = Path(__file__).with_name("northwind_tables.sql")


class ManagedModelTestRunner(DiscoverRunner):
    """Force managed = True on all models before creating the test database."""

    def setup_databases(self, **kwargs):
        for model in apps.get_models():
            model._meta.managed = True
        return super().setup_databases(**kwargs)

    def teardown_databases(self, old_config, **kwargs):
        super().teardown_databases(old_config, **kwargs)
        for model in apps.get_models():
            model._meta.managed = model._meta.original_attrs.get("managed", True)


class NorthwindTablesTestRunner(DiscoverRunner):
    """Create the real Northwind tables before the migrations run."""

    def setup_databases(self, **kwargs):
        pre_migrate.connect(create_northwind_tables)
        try:
            return super().setup_databases(**kwargs)
        finally:
            pre_migrate.disconnect(create_northwind_tables)


def create_northwind_tables(using: str, **kwargs) -> None:
    """Create the Northwind tables in an empty test database."""
    connection = connections[using]
    if "suppliers" in connection.introspection.table_names():
        return
    with connection.cursor() as cursor:
        cursor.execute(NORTHWIND_TABLES.read_text(encoding="utf-8"))
