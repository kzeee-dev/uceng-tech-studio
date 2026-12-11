import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from contextvars import ContextVar, Token
from uuid import UUID

from pathlib import Path

from .config import settings


_tenant_id: ContextVar[str | None] = ContextVar("uceng_tenant_id", default=None)


def set_database_tenant(user_id: str) -> Token:
    """Select an isolated SQLite file using a verified Supabase UUID."""
    normalized = str(UUID(user_id))
    return _tenant_id.set(normalized)


def reset_database_tenant(token: Token) -> None:
    _tenant_id.reset(token)


def active_database_path() -> Path:
    tenant_id = _tenant_id.get()
    if tenant_id is None:
        return settings.db_path
    return settings.db_path.parent / "tenants" / f"{tenant_id}.db"


def initialize_database():
    # Shared PostgreSQL schemas are provisioned only by reviewed Alembic deploy steps.
    if settings.database_url.strip():
        return
    db_path = active_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS checkpoint_events (id INTEGER PRIMARY KEY AUTOINCREMENT, checkpoint TEXT NOT NULL, status TEXT NOT NULL, details TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS research_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                source_url TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS trend_ideas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                angle TEXT NOT NULL,
                audience TEXT NOT NULL,
                content_format TEXT NOT NULL,
                hook TEXT NOT NULL,
                validation_note TEXT NOT NULL,
                niche TEXT NOT NULL,
                source_type TEXT NOT NULL DEFAULT 'ai_idea',
                status TEXT NOT NULL DEFAULT 'new',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS generated_scripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                content_format TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL,
                tone TEXT NOT NULL,
                script_text TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS storyboards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                script_id INTEGER,
                title TEXT NOT NULL,
                storyboard_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS media_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                media_type TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                upload_status TEXT NOT NULL DEFAULT 'ready',
                sha256 TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute("""CREATE TABLE IF NOT EXISTS render_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_media_id INTEGER NOT NULL,
            audio_media_id INTEGER,
            status TEXT NOT NULL DEFAULT 'queued',
            aspect_ratio TEXT NOT NULL,
            output_media_id INTEGER,
            error_message TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS publishing_packs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            script_id INTEGER NOT NULL,
            platform TEXT NOT NULL,
            pack_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS publishing_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            platform TEXT NOT NULL,
            content_format TEXT NOT NULL,
            caption TEXT NOT NULL DEFAULT '',
            scheduled_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS channel_identity (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            identity_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS visual_asset_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            topic TEXT NOT NULL,
            content_format TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS visual_asset_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            asset_id TEXT NOT NULL,
            scene_number INTEGER NOT NULL,
            asset_type TEXT NOT NULL,
            priority TEXT NOT NULL,
            reason TEXT NOT NULL,
            subject_brief TEXT NOT NULL,
            generation_or_capture_prompt TEXT NOT NULL,
            continuity_group TEXT NOT NULL,
            continuity_requirements TEXT NOT NULL,
            verification_requirements TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'planned',
            source_reference TEXT NOT NULL DEFAULT '',
            license_notes TEXT NOT NULL DEFAULT '',
            verification_notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(plan_id) REFERENCES visual_asset_plans(id) ON DELETE CASCADE
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS production_qa_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            target_platform TEXT NOT NULL,
            video_reference TEXT NOT NULL,
            duration_seconds INTEGER,
            scene_reviews_json TEXT NOT NULL,
            global_review_json TEXT NOT NULL,
            reviewer_attested INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'needs_review',
            evaluation_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(plan_id) REFERENCES visual_asset_plans(id) ON DELETE CASCADE
        )""")
        # Keep existing SQLite workspaces compatible with the additive render schema.
        media_asset_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(media_assets)").fetchall()
        }
        if "upload_status" not in media_asset_columns:
            conn.execute("ALTER TABLE media_assets ADD COLUMN upload_status TEXT NOT NULL DEFAULT 'ready'")
        if "sha256" not in media_asset_columns:
            conn.execute("ALTER TABLE media_assets ADD COLUMN sha256 TEXT")
        render_job_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(render_jobs)").fetchall()
        }
        if "audio_media_id" not in render_job_columns:
            conn.execute("ALTER TABLE render_jobs ADD COLUMN audio_media_id INTEGER")
        conn.execute("""CREATE TABLE IF NOT EXISTS api_rate_limits (
            user_id TEXT NOT NULL,
            bucket_key TEXT NOT NULL,
            window_id INTEGER NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, bucket_key, window_id)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS custom_style_presets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            narrative_style_id TEXT NOT NULL,
            visual_profile_id TEXT NOT NULL,
            overrides_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.commit()


@contextmanager
def database_connection():
    if settings.database_url.strip():
        raise RuntimeError("The legacy sqlite3 connection is disabled when DATABASE_URL is configured.")
    db_path = active_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _normalize_database_url(database_url: str) -> str:
    """Normalize provider-neutral PostgreSQL URLs to the pinned psycopg 3 driver."""
    from sqlalchemy.engine import make_url

    url = make_url(database_url)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername == "postgres":
        url = url.set(drivername="postgresql+psycopg")
    if url.get_backend_name() != "postgresql":
        raise ValueError("DATABASE_URL must use PostgreSQL for shared multi-user mode.")
    return url.render_as_string(hide_password=False)


@lru_cache(maxsize=4)
def _shared_postgres_engine(database_url: str):
    from sqlalchemy import create_engine

    return create_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)


def verify_postgres_runtime_role() -> None:
    """Ensure the production runtime login cannot bypass RLS or own application tables."""
    from sqlalchemy import text
    if not settings.database_url.strip():
        raise RuntimeError("Production runtime requires a PostgreSQL database role.")
    with core_database_connection() as connection:
        if connection.dialect.name != "postgresql":
            raise RuntimeError("Production runtime database must be PostgreSQL.")
        role = connection.execute(text("""
            SELECT r.rolsuper, r.rolbypassrls,
                   EXISTS (
                       SELECT 1
                       FROM pg_class c
                       JOIN pg_namespace n ON n.oid = c.relnamespace
                       WHERE n.nspname = current_schema()
                         AND c.relkind IN ('r', 'p')
                         AND c.relowner = r.oid
                   ) AS owns_application_tables,
                   EXISTS (
                       SELECT 1 FROM pg_namespace n
                       WHERE n.nspname = current_schema() AND n.nspowner = r.oid
                   ) AS owns_application_schema,
                   has_schema_privilege(current_user, current_schema(), 'CREATE') AS can_create_schema_objects
            FROM pg_roles r
            WHERE r.rolname = current_user
        """)).mappings().one_or_none()
    if (role is None or role["rolsuper"] or role["rolbypassrls"] or role["owns_application_tables"]
            or role["owns_application_schema"] or role["can_create_schema_objects"]):
        raise RuntimeError(
            "Production runtime role must be non-superuser, NOBYPASSRLS, non-owner of schema/tables, and have no DDL privileges."
        )


@contextmanager
def core_database_connection():
    """Open a tenant-scoped SQLAlchemy Core transaction.

    SQLite keeps one file per verified tenant. PostgreSQL uses a shared engine
    and transaction-local tenant context consumed by FORCE ROW LEVEL SECURITY.
    """
    database_url = settings.database_url.strip()
    if database_url:
        from sqlalchemy import text

        normalized_url = _normalize_database_url(database_url)
        engine = _shared_postgres_engine(normalized_url)
        tenant_id = _tenant_id.get()
        with engine.begin() as connection:
            if tenant_id is not None:
                connection.execute(
                    text("SELECT set_config('app.current_user_id', :tenant_id, true)"),
                    {"tenant_id": tenant_id},
                )
            yield connection
        return

    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL
    from sqlalchemy.pool import NullPool

    db_path = active_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(db_path)),
        connect_args={"check_same_thread": False},
        poolclass=NullPool,
    )
    try:
        with engine.begin() as connection:
            yield connection
    finally:
        engine.dispose()
