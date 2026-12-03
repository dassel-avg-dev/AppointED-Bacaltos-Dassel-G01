"""Database configuration helper with local SQLite fallback."""

import os
import sys
from pathlib import Path

import dj_database_url
import psycopg


def _probe_postgres(config):
    """Return True when PostgreSQL accepts a short-timeout connection."""
    options = config.get("OPTIONS") or {}
    kwargs = {
        "host": config.get("HOST") or "localhost",
        "port": config.get("PORT") or "5432",
        "dbname": config.get("NAME") or "postgres",
        "user": config.get("USER") or "postgres",
        "password": config.get("PASSWORD") or "",
        "connect_timeout": 3,
    }
    if options.get("sslmode"):
        kwargs["sslmode"] = options["sslmode"]
    with psycopg.connect(**kwargs):
        return True


def resolve_database_config(base_dir, env=None, probe_postgres=None):
    """Resolve PostgreSQL from DATABASE_URL or DB_* env vars; fall back to local SQLite if unreachable."""
    env = os.environ if env is None else env
    probe = _probe_postgres if probe_postgres is None else probe_postgres
    sqlite_cfg = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": Path(base_dir) / "db.sqlite3",
    }
    on_render = bool(
        (env.get("RENDER") or "").strip() or (env.get("RENDER_EXTERNAL_HOSTNAME") or "").strip()
    )

    db_url = (env.get("DATABASE_URL") or "").strip()
    db_host = (env.get("DB_HOST") or "").strip()

    if db_url:
        try:
            config = dj_database_url.parse(db_url, conn_max_age=600, conn_health_checks=True)
        except Exception:
            if on_render:
                raise
            sys.stderr.write(
                "Warning: Invalid DATABASE_URL; falling back to local SQLite (db.sqlite3).\n"
            )
            return sqlite_cfg
    elif db_host:
        sslmode = (env.get("DB_SSLMODE") or "require").strip() or "require"
        config = {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": db_host,
            "NAME": (env.get("DB_NAME") or "postgres").strip() or "postgres",
            "USER": (env.get("DB_USER") or "postgres").strip() or "postgres",
            "PASSWORD": env.get("DB_PASSWORD") or "",
            "PORT": (env.get("DB_PORT") or "5432").strip() or "5432",
            "CONN_MAX_AGE": 600,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"sslmode": sslmode},
        }
    else:
        return sqlite_cfg

    if "postgresql" in config.get("ENGINE", "") and not on_render:
        try:
            if not probe(config):
                raise RuntimeError("PostgreSQL probe returned False")
        except Exception:
            sys.stderr.write(
                "Warning: PostgreSQL connection unavailable; falling back to local SQLite (db.sqlite3).\n"
            )
            return sqlite_cfg

    return config
