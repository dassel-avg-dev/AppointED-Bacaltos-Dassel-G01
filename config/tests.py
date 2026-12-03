import io
from contextlib import redirect_stderr
from pathlib import Path

from django.test import SimpleTestCase

from config.db import resolve_database_config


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
