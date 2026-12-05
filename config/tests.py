import io
import os
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.db import resolve_database_config
from config.settings import _validate_secret_key


class ResolveDatabaseConfigTests(SimpleTestCase):
    def setUp(self):
        self.base_dir = Path("/tmp/appointed-test")
        self.expected_sqlite = {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": self.base_dir / "db.sqlite3",
        }

    def test_database_url_with_successful_probe_returns_postgres_config(self):
        env = {"DATABASE_URL": "postgres://appuser:secret@db.example.com:5432/appointed"}
        cfg = resolve_database_config(self.base_dir, env=env, probe_postgres=lambda _: True)
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(cfg["HOST"], "db.example.com")
        self.assertEqual(cfg["NAME"], "appointed")
        self.assertEqual(cfg["USER"], "appuser")

    def test_db_env_vars_with_successful_probe_returns_postgres_config(self):
        env = {
            "DB_HOST": "pg.internal",
            "DB_NAME": "appointed_db",
            "DB_USER": "appointed_user",
            "DB_PASSWORD": "pw",
        }
        cfg = resolve_database_config(self.base_dir, env=env, probe_postgres=lambda _: True)
        self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(cfg["HOST"], "pg.internal")
        self.assertEqual(cfg["NAME"], "appointed_db")
        self.assertEqual(cfg["USER"], "appointed_user")
        self.assertEqual(cfg["PASSWORD"], "pw")

    def test_missing_config_falls_back_to_sqlite(self):
        cfg = resolve_database_config(self.base_dir, env={}, probe_postgres=lambda _: True)
        self.assertEqual(cfg, self.expected_sqlite)

    def test_malformed_database_url_falls_back_to_sqlite_locally(self):
        env = {"DATABASE_URL": "://not-a-valid-url"}
        with redirect_stderr(io.StringIO()):
            cfg = resolve_database_config(self.base_dir, env=env, probe_postgres=lambda _: True)
        self.assertEqual(cfg, self.expected_sqlite)

    def test_failed_postgres_probe_falls_back_to_sqlite_locally(self):
        env = {"DATABASE_URL": "postgres://appuser:secret@localhost:5432/appointed"}

        def failing_probe(_):
            raise ConnectionError("connection refused")

        with redirect_stderr(io.StringIO()):
            cfg = resolve_database_config(self.base_dir, env=env, probe_postgres=failing_probe)
        self.assertEqual(cfg, self.expected_sqlite)

    def test_on_render_does_not_fall_back_to_sqlite(self):
        def failing_probe(_):
            raise AssertionError("probe should not be used to fall back on Render")

        for render_env in (
            {"RENDER": "1", "DATABASE_URL": "postgres://u:p@db.render.com:5432/app"},
            {
                "RENDER_EXTERNAL_HOSTNAME": "appointed.onrender.com",
                "DB_HOST": "pg.render.com",
                "DB_NAME": "app",
                "DB_USER": "u",
                "DB_PASSWORD": "p",
            },
        ):
            cfg = resolve_database_config(
                self.base_dir, env=render_env, probe_postgres=failing_probe
            )
            self.assertEqual(cfg["ENGINE"], "django.db.backends.postgresql")

        with self.assertRaises(Exception):
            resolve_database_config(
                self.base_dir,
                env={"RENDER": "1", "DATABASE_URL": "://not-a-valid-url"},
                probe_postgres=failing_probe,
            )


class ProductionSettingsTests(SimpleTestCase):
    def test_placeholder_secret_key_raises_when_debug_off_outside_tests(self):
        for bad_key in ("", "change-me", "django-insecure-local-dev-only", "dev-insecure-key-change-me"):
            with self.subTest(bad_key=bad_key), self.assertRaises(ImproperlyConfigured):
                _validate_secret_key(bad_key, debug=False, is_testing=False)

    def test_secret_key_allows_placeholders_in_debug_or_test_and_real_key_in_prod(self):
        _validate_secret_key("django-insecure-local-dev-only", debug=True, is_testing=False)
        _validate_secret_key("django-insecure-local-dev-only", debug=False, is_testing=True)
        _validate_secret_key("a-very-long-random-production-secret-key-value-1234567890", debug=False, is_testing=False)

    def test_subprocess_check_fails_when_debug_off_and_secret_key_placeholder(self):
        env = os.environ.copy()
        env.update(
            {
                "DEBUG": "False",
                "SECRET_KEY": "django-insecure-local-dev-only",
                "DATABASE_URL": "sqlite:///db.sqlite3",
            }
        )
        proc = subprocess.run(
            [sys.executable, "manage.py", "check"],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Set a real SECRET_KEY when DEBUG is off.", proc.stderr + proc.stdout)

    def test_subprocess_https_defaults_enabled_and_hsts_zero_when_debug_off(self):
        env = os.environ.copy()
        env.update(
            {
                "DEBUG": "False",
                "SECRET_KEY": "prod-strong-random-secret-key-0123456789abcdef0123456789abcdef",
                "DATABASE_URL": "sqlite:///db.sqlite3",
                "SECURE_HTTPS": "",
                "SECURE_HSTS_SECONDS": "0",
            }
        )
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import os, django; "
                    "os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; "
                    "django.setup(); "
                    "from django.conf import settings; "
                    "print(settings.SECURE_HTTPS, settings.SECURE_SSL_REDIRECT, "
                    "settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, "
                    "settings.SECURE_HSTS_SECONDS, settings.SECURE_PROXY_SSL_HEADER)"
                ),
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            proc.stdout.strip(),
            "True True True True 0 ('HTTP_X_FORWARDED_PROTO', 'https')",
        )
