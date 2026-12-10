"""Add explicit media upload lifecycle state.

Revision ID: 0005_media_upload_state
Revises: 0004_render_audio_reference
"""
from alembic import op
from sqlalchemy import Column, Text, inspect, text

revision = "0005_media_upload_state"
down_revision = "0004_render_audio_reference"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("media_assets")}
    if "upload_status" not in columns:
        op.add_column(
            "media_assets",
            Column("upload_status", Text, nullable=False, server_default=text("'ready'")),
        )


def downgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("media_assets")}
    if "upload_status" in columns:
        op.drop_column("media_assets", "upload_status")
