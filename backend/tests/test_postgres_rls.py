"""Disposable PostgreSQL integration test for tenant RLS and composite FKs."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app import database
from app.config import settings
from app.style_engine import ChannelIdentityRequest, get_channel_identity, save_channel_identity

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL", "")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="TEST_POSTGRES_URL is not configured")


def _schema_url(url: str, schema: str) -> str:
    parsed = make_url(url)
    query = dict(parsed.query)
    query["options"] = f"-csearch_path={schema}"
    return parsed.set(query=query).render_as_string(hide_password=False)


def _alembic_config(url: str) -> Config:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    # ConfigParser treats percent signs as interpolation markers.
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def test_postgres_forced_rls_isolates_accounts_and_tenant_foreign_keys(monkeypatch):
    schema = f"uceng_test_{uuid4().hex[:12]}"
    role = f"uceng_app_{uuid4().hex[:12]}"
    password = uuid4().hex
    admin_engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    role_created = False
    app_engine_url = None

    try:
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            connection.execute(text(
                f'CREATE ROLE "{role}" LOGIN PASSWORD \'{password}\' '
                "NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE"
            ))
            role_created = True
            connection.execute(text(f'GRANT USAGE ON SCHEMA "{schema}" TO "{role}"'))

        admin_schema_url = _schema_url(POSTGRES_URL, schema)
        config = _alembic_config(admin_schema_url)
        command.upgrade(config, "head")
        # Prove an empty PostgreSQL tenant schema can be rolled back and rebuilt.
        command.downgrade(config, "base")
        command.upgrade(config, "head")

        with admin_engine.begin() as connection:
            policy_rows = connection.execute(text("""
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = :schema AND c.relkind = 'r'
                  AND c.relname <> 'alembic_version'
            """), {"schema": schema}).mappings().all()
            assert len(policy_rows) == 15
            assert all(row["relrowsecurity"] and row["relforcerowsecurity"] for row in policy_rows)
            role_flags = connection.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = :role"),
                {"role": role},
            ).mappings().one()
            assert role_flags == {"rolsuper": False, "rolbypassrls": False}
            connection.execute(text(
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "{schema}" TO "{role}"'
            ))
            connection.execute(text(
                f'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA "{schema}" TO "{role}"'
            ))

        app_url = make_url(POSTGRES_URL).set(
            username=role,
            password=password,
            query={**dict(make_url(POSTGRES_URL).query), "options": f"-csearch_path={schema}"},
        ).render_as_string(hide_password=False)
        app_engine_url = app_url
        monkeypatch.setattr(settings, "database_url", app_url)
        database._shared_postgres_engine.cache_clear()

        account_a, account_b = str(uuid4()), str(uuid4())
        token_a = database.set_database_tenant(account_a)
        try:
            with database.core_database_connection() as connection:
                script_a = connection.execute(
                    text("""INSERT INTO generated_scripts
                    (title, topic, content_format, duration_seconds, tone, script_text)
                    VALUES ('A', 'topic A', 'youtube_short', 30, 'plain', 'script A')
                    RETURNING id""")
                ).scalar_one()
                plan_a = connection.execute(
                    text("""INSERT INTO visual_asset_plans (title, topic, content_format)
                    VALUES ('Plan A', 'topic A', 'youtube_short') RETURNING id""")
                ).scalar_one()
            save_channel_identity(ChannelIdentityRequest(channel_name="Channel A"))
            assert get_channel_identity()["identity"]["channel_name"] == "Channel A"
        finally:
            database.reset_database_tenant(token_a)

        token_b = database.set_database_tenant(account_b)
        try:
            with database.core_database_connection() as connection:
                assert connection.execute(
                    text("SELECT COUNT(*) FROM generated_scripts")
                ).scalar_one() == 0
                connection.execute(text(
                    """INSERT INTO generated_scripts
                    (title, topic, content_format, duration_seconds, tone, script_text)
                    VALUES ('B', 'topic B', 'youtube_short', 30, 'plain', 'script B')"""
                ))
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(
                            text("""INSERT INTO visual_asset_items
                        (plan_id, asset_id, scene_number, asset_type, priority, reason, subject_brief,
                         generation_or_capture_prompt, continuity_group, continuity_requirements,
                         verification_requirements)
                        VALUES (:plan_id, 'foreign-plan', 1, 'diagram', 'high', 'reason', 'brief',
                                'prompt', 'group', 'continuity', 'verify')"""),
                            {"plan_id": plan_a},
                        )
            save_channel_identity(ChannelIdentityRequest(channel_name="Channel B"))
            assert get_channel_identity()["identity"]["channel_name"] == "Channel B"
        finally:
            database.reset_database_tenant(token_b)

        token_a = database.set_database_tenant(account_a)
        try:
            with database.core_database_connection() as connection:
                scripts = connection.execute(
                    text("SELECT title FROM generated_scripts ORDER BY title")
                ).scalars().all()
                assert scripts == ["A"]
                assert connection.execute(
                    text("SELECT COUNT(*) FROM visual_asset_plans")
                ).scalar_one() == 1
            assert get_channel_identity()["identity"]["channel_name"] == "Channel A"
        finally:
            database.reset_database_tenant(token_a)

        # Without verified tenant context, FORCE RLS must reveal no tenant rows.
        with database.core_database_connection() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM generated_scripts")).scalar_one() == 0
        with pytest.raises(IntegrityError):
            with database.core_database_connection() as connection:
                connection.execute(text("""INSERT INTO generated_scripts
                    (title, topic, content_format, duration_seconds, tone, script_text)
                    VALUES ('anonymous', 'topic', 'youtube_short', 30, 'plain', 'must fail')"""))

    finally:
        if app_engine_url:
            engine = database._shared_postgres_engine(database._normalize_database_url(app_engine_url))
            engine.dispose()
            database._shared_postgres_engine.cache_clear()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            if role_created:
                connection.execute(text(f'DROP ROLE IF EXISTS "{role}"'))
        admin_engine.dispose()
