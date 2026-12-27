"""
Test-specific settings.

Uses SQLite in-memory so tests run without a PostgreSQL server.
Forces all models to ``managed = True`` via a custom test runner so
the test database can create tables for Northwind's unmanaged models.
Disables migrations so Django creates tables directly from models.

These tables look the way the models say, not the way the real database does.
``postgres_test_settings`` runs the same tests on the real table definitions.
"""

import os

# A test run never reads your own config.toml, so it also works in a fresh clone
os.environ["NORTHWIND_CONFIG"] = "config.example.toml"

from .settings import *  # noqa: E402, F401, F403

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
    "stock": None,
    "portal": None,
    "simulation": None,
    "auth": None,
    "contenttypes": None,
    "sessions": None,
    "admin": None,
}

# --- Password hashing: use fast hasher for tests ---
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# --- Static files: found when asked for, so the tests don't need collectstatic ---
WHITENOISE_AUTOREFRESH = True
WHITENOISE_USE_FINDERS = True
