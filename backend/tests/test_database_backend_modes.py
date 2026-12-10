from contextlib import contextmanager
from uuid import uuid4

import pytest

from app import database
from app.config import settings


def test_postgres_url_is_normalized_to_psycopg_driver():
    normalized = database._normalize_database_url(
        "postgresql://beta_user:example-password@localhost:5432/uceng_beta"
    )
    assert normalized.startswith("postgresql+psycopg://")
    assert "localhost:5432/uceng_beta" in normalized


def test_postgres_mode_does_not_create_schema_implicitly(monkeypatch):
    monkeypatch.setattr(settings, "database_url", "postgresql://user:pass@localhost/db")
    monkeypatch.setattr(
        database, "active_database_path",
        lambda: pytest.fail("PostgreSQL startup must not create a local SQLite schema"),
    )
    database.initialize_database()
    with pytest.raises(RuntimeError, match="legacy sqlite3 connection is disabled"):
        with database.database_connection():
            pass


def test_postgres_transaction_sets_verified_tenant_context(monkeypatch):
    tenant_id = str(uuid4())
    observed = {}

    class FakeConnection:
        def execute(self, statement, parameters):
            observed["sql"] = str(statement)
            observed["parameters"] = parameters

    class FakeEngine:
        @contextmanager
        def begin(self):
            yield FakeConnection()

    monkeypatch.setattr(settings, "database_url", "postgresql://user:pass@localhost/db")
    monkeypatch.setattr(database, "_shared_postgres_engine", lambda url: FakeEngine())
    token = database.set_database_tenant(tenant_id)
    try:
        with database.core_database_connection():
            pass
    finally:
        database.reset_database_tenant(token)

    assert "set_config('app.current_user_id'" in observed["sql"]
    assert observed["parameters"] == {"tenant_id": tenant_id}
