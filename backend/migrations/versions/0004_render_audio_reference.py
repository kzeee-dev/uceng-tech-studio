"""Persist optional render voice-over media references.

Revision ID: 0004_render_audio_reference
Revises: 0003_durable_render_queue
"""
from alembic import op
from sqlalchemy import Column, Integer, inspect, text

revision = "0004_render_audio_reference"
down_revision = "0003_durable_render_queue"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("render_jobs")}
    if "audio_media_id" not in columns:
        op.add_column("render_jobs", Column("audio_media_id", Integer, nullable=True))

    if bind.dialect.name == "postgresql":
        exists = bind.execute(text("""
            SELECT 1 FROM pg_constraint
            WHERE conname = 'render_jobs_user_audio_media_fk'
        """)).first()
        if exists is None:
            op.create_foreign_key(
                "render_jobs_user_audio_media_fk",
                "render_jobs",
                "media_assets",
                ["user_id", "audio_media_id"],
                ["user_id", "id"],
            )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint(
            "render_jobs_user_audio_media_fk", "render_jobs", type_="foreignkey"
        )
    columns = {item["name"] for item in inspect(bind).get_columns("render_jobs")}
    if "audio_media_id" in columns:
        op.drop_column("render_jobs", "audio_media_id")
