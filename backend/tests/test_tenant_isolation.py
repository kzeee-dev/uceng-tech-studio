import sqlite3
from uuid import uuid4

from backend.app import database


def test_each_verified_user_gets_a_separate_database(tmp_path, monkeypatch):
    monkeypatch.setattr(database.settings, "database_path", str(tmp_path / "owner.db"))
    user_a, user_b = str(uuid4()), str(uuid4())

    token_a = database.set_database_tenant(user_a)
    try:
        path_a = database.active_database_path()
        with database.database_connection() as conn:
            conn.execute("CREATE TABLE private_data (value TEXT NOT NULL)")
            conn.execute("INSERT INTO private_data VALUES ('account A')")
    finally:
        database.reset_database_tenant(token_a)

    token_b = database.set_database_tenant(user_b)
    try:
        path_b = database.active_database_path()
        assert path_a != path_b
        with database.database_connection() as conn:
            assert conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='private_data'"
            ).fetchone() is None
    finally:
        database.reset_database_tenant(token_b)

    assert database.active_database_path() == tmp_path / "owner.db"


def test_database_tenant_rejects_non_uuid_identity():
    import pytest
    with pytest.raises(ValueError):
        database.set_database_tenant("../shared")
