"""Tests for the settings that ``config.toml`` decides over."""

from __future__ import annotations

import os
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

CONFIG = """
[django]
secret_key = "only for this test"
debug = {debug}
allowed_hosts = ["example.com"]

[database]
engine = "django.db.backends.postgresql"
name = "northwind"
user = "postgres"
password = ""
host = "localhost"
port = "5432"
"""


class ConfigTest(SimpleTestCase):
    def _load(self, *, debug: str = "false", more: str = "", encoding: str = "utf-8") -> dict[str, Any]:
        """The settings that come out of a config file."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "config.toml"
            path.write_text(CONFIG.format(debug=debug) + more, encoding=encoding)
            return self._load_file(path)

    @staticmethod
    def _load_file(path: Path) -> dict[str, Any]:
        with mock.patch.dict(os.environ, NORTHWIND_CONFIG=str(path)):
            return runpy.run_path(str(settings.BASE_DIR / "northwind" / "settings.py"))

    def _https_switches(self, **config: str) -> set[bool]:
        loaded = self._load(**config)
        return {loaded[name] for name in ("SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE")}

    def test_https_is_on_when_the_site_goes_online(self):
        self.assertEqual(self._https_switches(debug="true"), {False})
        self.assertEqual(self._https_switches(debug="false"), {True})
        self.assertEqual(self._https_switches(debug="false", more="[https]\nenabled = false"), {False})
        self.assertEqual(self._https_switches(debug="true", more="[https]\nenabled = true"), {True})

    def test_a_proxy_is_only_trusted_when_the_config_says_so(self):
        self.assertNotIn("SECURE_PROXY_SSL_HEADER", self._load())
        loaded = self._load(more="[https]\nbehind_proxy = true\nhsts_seconds = 3600")
        self.assertEqual(loaded["SECURE_PROXY_SSL_HEADER"], ("HTTP_X_FORWARDED_PROTO", "https"))
        self.assertEqual(loaded["SECURE_HSTS_SECONDS"], 3600)

    def test_a_config_saved_by_windows_powershell_can_be_read(self):
        self.assertEqual(self._load(encoding="utf-8-sig")["ALLOWED_HOSTS"], ["example.com"])

    def test_a_missing_config_says_what_to_do(self):
        with self.assertRaisesMessage(FileNotFoundError, "Copy config.example.toml to config.toml"):
            self._load_file(Path("nowhere") / "config.toml")
