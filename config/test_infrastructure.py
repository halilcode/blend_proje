"""Database, cache and package checks: the tests must run on the services CI starts (#41)."""

import os
import runpy
from importlib.util import find_spec
from unittest import mock, skipUnless

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, TestCase

SETTINGS_FILE = settings.BASE_DIR / "config" / "settings.py"


def load_settings(**env):
    """Run settings.py again with the given REDIS_URL (or without one)."""
    with mock.patch.dict(os.environ):
        os.environ.pop("REDIS_URL", None)
        os.environ.update(env)
        return runpy.run_path(str(SETTINGS_FILE))


class PackageTests(SimpleTestCase):
    def test_team_packages_are_installed(self):
        packages = ["psycopg", "gunicorn", "whitenoise", "redis", "openpyxl", "reportlab", "pypdf"]
        missing = [name for name in packages if find_spec(name) is None]
        self.assertEqual(missing, [])


class CacheSettingsTests(SimpleTestCase):
    def test_redis_is_used_when_redis_url_is_set(self):
        default = load_settings(REDIS_URL="redis://example:6379/0")["CACHES"]["default"]
        self.assertEqual(default["BACKEND"], "django.core.cache.backends.redis.RedisCache")
        self.assertEqual(default["LOCATION"], "redis://example:6379/0")

    def test_local_memory_is_used_without_redis_url(self):
        default = load_settings()["CACHES"]["default"]
        self.assertEqual(default["BACKEND"], "django.core.cache.backends.locmem.LocMemCache")

    def test_sessions_stay_in_the_database(self):
        # With sessions in the cache, the login page failed when Redis was down.
        self.assertEqual(settings.SESSION_ENGINE, "django.contrib.sessions.backends.db")

    @skipUnless(os.environ.get("REDIS_URL"), "REDIS_URL is not set")
    def test_value_is_written_to_and_read_from_redis(self):
        self.assertIn("RedisCache", settings.CACHES["default"]["BACKEND"])
        self.addCleanup(cache.delete, "ci-check")
        cache.set("ci-check", "ok", timeout=30)
        self.assertEqual(cache.get("ci-check"), "ok")


class DatabaseTests(TestCase):
    def test_tests_run_on_the_selected_database(self):
        # Guards against a "PostgreSQL" CI job that silently runs on SQLite.
        expected = "postgresql" if os.environ.get("DATABASE_ENGINE") == "postgresql" else "sqlite"
        self.assertEqual(connection.vendor, expected)
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            self.assertEqual(cursor.fetchone(), (1,))
