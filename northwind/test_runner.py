"""
Custom test runner that forces all models to managed = True.

This allows the test database (SQLite) to create tables for Northwind's
unmanaged models so the full test suite can run without PostgreSQL.
"""

from django.apps import apps
from django.test.runner import DiscoverRunner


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
