from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.db_schema import LEGACY_TABLE_NAMES


def _config(database_path):
    from pathlib import Path

    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path}")
    return config


def test_alembic_upgrade_and_downgrade_on_disposable_sqlite(tmp_path):
    database_path = tmp_path / "migration-test.db"
    config = _config(database_path)

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite+pysqlite:///{database_path}")
    try:
        assert set(inspect(engine).get_table_names()) == LEGACY_TABLE_NAMES | {"alembic_version"}
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(f"sqlite+pysqlite:///{database_path}")
    try:
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    finally:
        engine.dispose()
