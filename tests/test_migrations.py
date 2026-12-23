"""Миграции Alembic: upgrade -> downgrade -> upgrade на временной SQLite-БД."""
import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect

EXPECTED = {"departments", "users", "upload_logs", "sales", "metric_settings", "kpi"}


def _alembic(url, *args):
    env = {**os.environ, "DATABASE_URL": url, "PYTHONPATH": "."}
    subprocess.run([sys.executable, "-m", "alembic", *args], check=True, env=env,
                   capture_output=True)


def test_upgrade_downgrade_cycle(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    _alembic(url, "upgrade", "head")
    insp = inspect(create_engine(url))
    assert EXPECTED <= set(insp.get_table_names())
    assert "description" in [c["name"] for c in insp.get_columns("metric_settings")]

    _alembic(url, "downgrade", "-1")          # 0003 -> 0002: исчезает kpi
    assert "kpi" not in inspect(create_engine(url)).get_table_names()
    _alembic(url, "downgrade", "-1")          # 0002 -> 0001: исчезает description
    insp = inspect(create_engine(url))
    assert "description" not in [c["name"] for c in insp.get_columns("metric_settings")]

    _alembic(url, "downgrade", "base")
    assert set(inspect(create_engine(url)).get_table_names()) == {"alembic_version"}
    _alembic(url, "upgrade", "head")
    _alembic(url, "check")          # модели и схема не расходятся
