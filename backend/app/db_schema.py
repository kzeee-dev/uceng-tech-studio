"""SQLAlchemy Core metadata for the legacy UCENG TECH STUDIO schema.

This metadata is a migration baseline only. Runtime routes still use the
existing SQLite adapter until the call-site migration is completed and tested.
Keep this schema aligned with database.py until Alembic owns schema creation.
"""
from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    text,
)

metadata = MetaData()

def _id():
    return Column("id", Integer, primary_key=True, autoincrement=True)

def _created():
    return Column("created_at", Text, nullable=False, server_default=text("CURRENT_TIMESTAMP"))

def _updated():
    return Column("updated_at", Text, nullable=False, server_default=text("CURRENT_TIMESTAMP"))

projects = Table(
    "projects", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("topic", Text, nullable=False, server_default=text("''")),
    Column("status", Text, nullable=False, server_default=text("'draft'")),
    _created(), _updated(), sqlite_autoincrement=True,
)

checkpoint_events = Table(
    "checkpoint_events", metadata, _id(),
    Column("checkpoint", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("details", Text, nullable=False, server_default=text("''")),
    _created(), sqlite_autoincrement=True,
)

research_sources = Table(
    "research_sources", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("source_url", Text, nullable=False),
    Column("notes", Text, nullable=False, server_default=text("''")),
    Column("verification_status", Text, nullable=False, server_default=text("'unverified'")),
    _created(), sqlite_autoincrement=True,
)

trend_ideas = Table(
    "trend_ideas", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("angle", Text, nullable=False),
    Column("audience", Text, nullable=False),
    Column("content_format", Text, nullable=False),
    Column("hook", Text, nullable=False),
    Column("validation_note", Text, nullable=False),
    Column("niche", Text, nullable=False),
    Column("source_type", Text, nullable=False, server_default=text("'ai_idea'")),
    Column("status", Text, nullable=False, server_default=text("'new'")),
    _created(), sqlite_autoincrement=True,
)

generated_scripts = Table(
    "generated_scripts", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("topic", Text, nullable=False),
    Column("content_format", Text, nullable=False),
    Column("duration_seconds", Integer, nullable=False),
    Column("tone", Text, nullable=False),
    Column("script_text", Text, nullable=False),
    _created(), sqlite_autoincrement=True,
)

storyboards = Table(
    "storyboards", metadata, _id(),
    Column("script_id", Integer),
    Column("title", Text, nullable=False),
    Column("storyboard_json", Text, nullable=False),
    _created(), sqlite_autoincrement=True,
)

media_assets = Table(
    "media_assets", metadata, _id(),
    Column("original_name", Text, nullable=False),
    Column("stored_name", Text, nullable=False),
    Column("media_type", Text, nullable=False),
    Column("mime_type", Text, nullable=False),
    Column("size_bytes", Integer, nullable=False),
    Column("upload_status", Text, nullable=False, server_default=text("'ready'")),
    Column("sha256", String(64), nullable=True),
    _created(), sqlite_autoincrement=True,
)

render_jobs = Table(
    "render_jobs", metadata, _id(),
    Column("source_media_id", Integer, nullable=False),
    Column("audio_media_id", Integer),
    Column("status", Text, nullable=False, server_default=text("'queued'")),
    Column("aspect_ratio", Text, nullable=False),
    Column("output_media_id", Integer),
    Column("error_message", Text, nullable=False, server_default=text("''")),
    _created(), _updated(), sqlite_autoincrement=True,
)

publishing_packs = Table(
    "publishing_packs", metadata, _id(),
    Column("script_id", Integer, nullable=False),
    Column("platform", Text, nullable=False),
    Column("pack_json", Text, nullable=False),
    _created(), sqlite_autoincrement=True,
)

publishing_items = Table(
    "publishing_items", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("platform", Text, nullable=False),
    Column("content_format", Text, nullable=False),
    Column("caption", Text, nullable=False, server_default=text("''")),
    Column("scheduled_at", Text, nullable=False),
    Column("status", Text, nullable=False, server_default=text("'draft'")),
    _created(), _updated(), sqlite_autoincrement=True,
)

channel_identity = Table(
    "channel_identity", metadata,
    Column("id", Integer, primary_key=True),
    Column("identity_json", Text, nullable=False),
    _updated(),
    CheckConstraint("id = 1", name="ck_channel_identity_singleton"),
)

visual_asset_plans = Table(
    "visual_asset_plans", metadata, _id(),
    Column("title", Text, nullable=False),
    Column("topic", Text, nullable=False),
    Column("content_format", Text, nullable=False),
    _created(), sqlite_autoincrement=True,
)

visual_asset_items = Table(
    "visual_asset_items", metadata, _id(),
    Column("plan_id", Integer, ForeignKey("visual_asset_plans.id", ondelete="CASCADE"), nullable=False),
    Column("asset_id", Text, nullable=False),
    Column("scene_number", Integer, nullable=False),
    Column("asset_type", Text, nullable=False),
    Column("priority", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("subject_brief", Text, nullable=False),
    Column("generation_or_capture_prompt", Text, nullable=False),
    Column("continuity_group", Text, nullable=False),
    Column("continuity_requirements", Text, nullable=False),
    Column("verification_requirements", Text, nullable=False),
    Column("status", Text, nullable=False, server_default=text("'planned'")),
    Column("source_reference", Text, nullable=False, server_default=text("''")),
    Column("license_notes", Text, nullable=False, server_default=text("''")),
    Column("verification_notes", Text, nullable=False, server_default=text("''")),
    _created(), _updated(), sqlite_autoincrement=True,
)

production_qa_reviews = Table(
    "production_qa_reviews", metadata, _id(),
    Column("plan_id", Integer, ForeignKey("visual_asset_plans.id", ondelete="CASCADE"), nullable=False),
    Column("title", Text, nullable=False),
    Column("target_platform", Text, nullable=False),
    Column("video_reference", Text, nullable=False),
    Column("duration_seconds", Integer),
    Column("scene_reviews_json", Text, nullable=False),
    Column("global_review_json", Text, nullable=False),
    Column("reviewer_attested", Integer, nullable=False, server_default=text("0")),
    Column("status", Text, nullable=False, server_default=text("'needs_review'")),
    Column("evaluation_json", Text, nullable=False),
    _created(), _updated(), sqlite_autoincrement=True,
)

custom_style_presets = Table(
    "custom_style_presets", metadata, _id(),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=text("''")),
    Column("narrative_style_id", Text, nullable=False),
    Column("visual_profile_id", Text, nullable=False),
    Column("overrides_json", Text, nullable=False, server_default=text("'{}'")),
    _created(), _updated(), sqlite_autoincrement=True,
)

LEGACY_TABLE_NAMES = frozenset({
    "projects",
    "checkpoint_events",
    "research_sources",
    "trend_ideas",
    "generated_scripts",
    "storyboards",
    "media_assets",
    "render_jobs",
    "publishing_packs",
    "publishing_items",
    "channel_identity",
    "visual_asset_plans",
    "visual_asset_items",
    "production_qa_reviews",
    "custom_style_presets",
})
