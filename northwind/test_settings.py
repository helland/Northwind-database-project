"""
Test-specific settings.

Uses SQLite in-memory so tests run without a PostgreSQL server.
Forces all models to ``managed = True`` via a custom test runner so
the test database can create tables for Northwind's unmanaged models.
Disables migrations so Django creates tables directly from models.
"""

from .settings import *  # noqa: F401, F403

# --- In-memory SQLite for speed ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# --- Custom test runner: forces managed = True ---
TEST_RUNNER = "northwind.test_runner.ManagedModelTestRunner"

# --- Disable migrations: create tables directly from model definitions ---
# This ensures our managed = True patch takes effect.
MIGRATION_MODULES = {
    "main": None,
    "account": None,
    "auth": None,
    "contenttypes": None,
    "sessions": None,
    "admin": None,
}

# --- Password hashing: use fast hasher for tests ---
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# --- Disable caching during tests ---
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.dummy.DummyCache",
    }
}
