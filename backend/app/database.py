import sqlite3
from contextlib import contextmanager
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
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        conn.execute("""CREATE TABLE IF NOT EXISTS render_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_media_id INTEGER NOT NULL,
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
    db_path = active_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def core_database_connection():
    """Open a bounded SQLAlchemy Core transaction for the active SQLite tenant."""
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
