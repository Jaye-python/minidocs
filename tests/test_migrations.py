"""Runs the Alembic migration against a fresh scratch database."""
import os

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url


def test_alembic_upgrade_applies_cleanly(tmp_path):
    from app.config import get_settings
    from app.db import _normalize_url

    base = make_url(get_settings().database_url)
    scratch_name = f"{base.database}_mig_scratch"
    scratch_url = base.set(database=scratch_name).render_as_string(hide_password=False)

    server_engine = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server_engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{scratch_name}"'))
        conn.execute(text(f'CREATE DATABASE "{scratch_name}"'))
    server_engine.dispose()

    original = os.environ.get("DATABASE_URL")
    try:
        os.environ["DATABASE_URL"] = scratch_url
        get_settings.cache_clear()

        cfg = Config("alembic.ini")
        cfg.set_main_option("script_location", "migrations")
        command.upgrade(cfg, "head")

        engine = create_engine(_normalize_url(scratch_url))
        tables = set(inspect(engine).get_table_names())
        engine.dispose()
        assert {"users", "documents", "document_shares"}.issubset(tables)

        command.downgrade(cfg, "base")

        engine = create_engine(_normalize_url(scratch_url))
        tables_after = set(inspect(engine).get_table_names())
        engine.dispose()
        assert not {"users", "documents", "document_shares"}.intersection(tables_after)
    finally:
        if original is not None:
            os.environ["DATABASE_URL"] = original
        get_settings.cache_clear()
        server_engine = create_engine(base.set(database="postgres"), isolation_level="AUTOCOMMIT")
        with server_engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{scratch_name}"'))
        server_engine.dispose()
