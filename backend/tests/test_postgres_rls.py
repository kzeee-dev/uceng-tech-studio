"""Disposable PostgreSQL integration test for tenant RLS and composite FKs."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import database, main
from app.auth import AuthenticatedUser
from app.render_worker import process_next_render_job
from app.config import settings
from app.style_engine import ChannelIdentityRequest, get_channel_identity, save_channel_identity
from app.rate_limits import enforce_usage_limit
from scripts.media_storage_inventory import begin_read_only_transaction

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


def test_postgres_forced_rls_isolates_accounts_and_tenant_foreign_keys(monkeypatch, tmp_path):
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
                  AND c.relname NOT IN ('alembic_version', 'render_queue')
            """), {"schema": schema}).mappings().all()
            assert len(policy_rows) == 16
            assert all(row["relrowsecurity"] and row["relforcerowsecurity"] for row in policy_rows)
            queue_policy = connection.execute(text("""
                SELECT c.relrowsecurity, c.relforcerowsecurity
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = :schema AND c.relname = 'render_queue'
            """), {"schema": schema}).mappings().one()
            assert queue_policy == {"relrowsecurity": False, "relforcerowsecurity": False}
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
        database.verify_postgres_runtime_role()

        with admin_engine.begin() as connection:
            connection.execute(text(f'GRANT CREATE ON SCHEMA "{schema}" TO "{role}"'))
        with pytest.raises(RuntimeError, match="DDL privileges"):
            database.verify_postgres_runtime_role()
        with admin_engine.begin() as connection:
            connection.execute(text(f'REVOKE CREATE ON SCHEMA "{schema}" FROM "{role}"'))
            connection.execute(text(f'CREATE TABLE "{schema}".runtime_role_probe (id INTEGER)'))
            connection.execute(text(f'ALTER TABLE "{schema}".runtime_role_probe OWNER TO "{role}"'))
        with pytest.raises(RuntimeError, match="non-owner"):
            database.verify_postgres_runtime_role()
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP TABLE "{schema}".runtime_role_probe'))
        database.verify_postgres_runtime_role()

        monkeypatch.setattr(settings, "database_url", POSTGRES_URL)
        database._shared_postgres_engine.cache_clear()
        with pytest.raises(RuntimeError, match="non-superuser"):
            database.verify_postgres_runtime_role()
        monkeypatch.setattr(settings, "database_url", app_url)
        database._shared_postgres_engine.cache_clear()
        database.verify_postgres_runtime_role()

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
            assert enforce_usage_limit(account_a, "integration", 1, 10)[0] is True
            blocked, retry_after = enforce_usage_limit(account_a, "integration", 1, 10)
            assert blocked is False
            assert retry_after >= 1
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
            assert enforce_usage_limit(account_b, "integration", 1, 10)[0] is True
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

        # Clear the autouse SQLite test fixture's tenant to prove fail-closed behavior.
        no_tenant_token = database._tenant_id.set(None)
        try:
            with database.core_database_connection() as connection:
                assert connection.execute(text("SELECT COUNT(*) FROM generated_scripts")).scalar_one() == 0
            with pytest.raises(DBAPIError):
                with database.core_database_connection() as connection:
                    connection.execute(text("""INSERT INTO generated_scripts
                        (title, topic, content_format, duration_seconds, tone, script_text)
                        VALUES ('anonymous', 'topic', 'youtube_short', 30, 'plain', 'must fail')"""))
        finally:
            database._tenant_id.reset(no_tenant_token)

        # Exercise the real FastAPI middleware, SQLAlchemy routes, and background render worker.
        def fake_auth(authorization):
            if authorization == "Bearer account-a":
                return AuthenticatedUser(id=account_a, email="a@example.invalid")
            if authorization == "Bearer account-b":
                return AuthenticatedUser(id=account_b, email="b@example.invalid")
            raise HTTPException(status_code=401, detail="Login diperlukan.")

        def fake_render(source, destination, aspect_ratio, voiceover=None, timeout_seconds=1800):
            assert source.is_file()
            assert aspect_ratio == "9:16"
            assert voiceover is not None and voiceover.is_file()
            destination.write_bytes(b"postgres-tenant-render")

        monkeypatch.setattr(main, "get_current_user", fake_auth)
        monkeypatch.setattr(main, "MEDIA_ROOT", tmp_path / "postgres-media")
        monkeypatch.setattr(main.shutil, "which", lambda name: "/usr/bin/ffmpeg")
        monkeypatch.setattr(main, "render_video_file", fake_render)

        headers_a = {"Authorization": "Bearer account-a"}
        headers_b = {"Authorization": "Bearer account-b"}
        with TestClient(main.app) as client:
            created_script = client.post(
                "/api/scripts",
                headers=headers_a,
                json={
                    "topic": "Naskah API PostgreSQL akun A",
                    "content_format": "youtube_short",
                    "duration_seconds": 30,
                    "tone": "informatif",
                    "script": "Naskah uji integrasi PostgreSQL untuk akun A.",
                },
            )
            assert created_script.status_code == 201
            assert any(
                item["title"] == created_script.json()["title"]
                for item in client.get("/api/scripts", headers=headers_a).json()["items"]
            )
            b_scripts = client.get("/api/scripts", headers=headers_b).json()["items"]
            assert all(item["title"] != created_script.json()["title"] for item in b_scripts)

            publishing = client.post(
                "/api/publishing/items",
                headers=headers_a,
                json={
                    "title": "Post privat A",
                    "platform": "youtube",
                    "content_format": "youtube_short",
                    "caption": "Hanya akun A",
                    "scheduled_at": "2026-12-10T18:00:00+07:00",
                    "status": "draft",
                },
            )
            assert publishing.status_code == 201
            assert client.get("/api/publishing/items", headers=headers_b).json()["items"] == []

            uploaded = client.post(
                "/api/media",
                headers=headers_a,
                files={"file": ("source.mp4", bytes.fromhex("000000186674797069736f6d") + b"postgres-private-source", "video/mp4")},
            )
            assert uploaded.status_code == 201
            media_id = uploaded.json()["id"]
            assert client.get("/api/media", headers=headers_b).json()["items"] == []
            assert client.get(f"/api/media/{media_id}/file", headers=headers_b).status_code == 404

            audio_upload = client.post(
                "/api/media",
                headers=headers_a,
                files={"file": ("voice.mp3", b"ID3" + b"private voiceover", "audio/mpeg")},
            )
            assert audio_upload.status_code == 201
            rendered = client.post(
                "/api/video/render",
                headers=headers_a,
                json={"media_id": media_id, "audio_media_id": audio_upload.json()["id"], "aspect_ratio": "9:16"},
            )
            assert rendered.status_code == 202
            job_id = rendered.json()["id"]
            assert rendered.json()["status"] == "queued"
            assert process_next_render_job() is True
            assert client.get(f"/api/video/jobs/{job_id}", headers=headers_a).json()["status"] == "completed"
            assert process_next_render_job() is False
            assert client.get(f"/api/video/jobs/{job_id}", headers=headers_b).status_code == 404
            assert client.get("/api/video/jobs", headers=headers_b).json()["items"] == []
            assert client.get("/api/media", headers=headers_b).json()["items"] == []

            asset_plan = client.post(
                "/api/production/visual-assets/plans",
                headers=headers_a,
                json={
                    "title": "Rencana privat A",
                    "topic": "Uji PostgreSQL",
                    "content_format": "youtube_short",
                    "assets": [{
                        "asset_id": "scene-1",
                        "scene_number": 1,
                        "asset_type": "diagram",
                        "priority": "high",
                        "reason": "Uji isolasi",
                        "subject_brief": "Diagram privat",
                        "generation_or_capture_prompt": "Diagram untuk pengujian",
                        "continuity_group": "test",
                        "continuity_requirements": "Konsisten",
                        "verification_requirements": "Periksa hasil",
                    }],
                },
            )
            assert asset_plan.status_code == 201
            plan_id = asset_plan.json()["plan"]["id"]
            assert client.get(
                f"/api/production/visual-assets/plans/{plan_id}", headers=headers_b
            ).status_code == 404

            qa = client.post(
                "/api/production/qa/reviews",
                headers=headers_a,
                json={
                    "plan_id": plan_id,
                    "title": "QA privat A",
                    "target_platform": "youtube",
                    "video_reference": "render lokal",
                    "scene_reviews": [{"scene_number": 1}],
                    "global_review": {},
                    "reviewer_attested": False,
                },
            )
            assert qa.status_code == 201
            assert client.get(
                f"/api/production/qa/reviews/{qa.json()['id']}", headers=headers_b
            ).status_code == 404
            assert client.get("/api/production/qa/reviews", headers=headers_b).json()["items"] == []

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


def test_postgres_tenant_migration_refuses_nonempty_legacy_schema():
    schema = f"uceng_legacy_{uuid4().hex[:12]}"
    admin_engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    try:
        with admin_engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        schema_url = _schema_url(POSTGRES_URL, schema)
        config = _alembic_config(schema_url)
        command.upgrade(config, "0001_legacy_schema")

        scoped_engine = create_engine(schema_url)
        try:
            with scoped_engine.begin() as connection:
                connection.execute(text("""INSERT INTO generated_scripts
                    (title, topic, content_format, duration_seconds, tone, script_text)
                    VALUES ('legacy-owner-row', 'topic', 'youtube_short', 30, 'plain', 'must remain unmapped')"""))
        finally:
            scoped_engine.dispose()

        with pytest.raises(DBAPIError):
            command.upgrade(config, "head")

        scoped_engine = create_engine(schema_url)
        try:
            from sqlalchemy import inspect

            assert "user_id" not in {
                column["name"] for column in inspect(scoped_engine).get_columns("projects")
            }
        finally:
            scoped_engine.dispose()
    finally:
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin_engine.dispose()



def test_media_inventory_database_transaction_is_read_only():
    engine = create_engine(POSTGRES_URL, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            with connection.begin():
                begin_read_only_transaction(connection)
                assert connection.execute(text("SHOW transaction_read_only")).scalar_one() in ("on", True)
                with pytest.raises(DBAPIError):
                    with connection.begin_nested():
                        connection.execute(text("CREATE TEMP TABLE media_audit_write_probe (id INTEGER)"))
    finally:
        engine.dispose()
