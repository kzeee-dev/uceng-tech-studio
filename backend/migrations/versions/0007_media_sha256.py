"""Persist trusted SHA-256 digests for uploaded media.

Revision ID: 0007_media_sha256
Revises: 0006_api_rate_limits
"""
from alembic import op
from sqlalchemy import Column, String, inspect

revision = "0007_media_sha256"
down_revision = "0006_api_rate_limits"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("media_assets")}
    if "sha256" not in columns:
        op.add_column("media_assets", Column("sha256", String(64), nullable=True))


def downgrade():
    bind = op.get_bind()
    columns = {item["name"] for item in inspect(bind).get_columns("media_assets")}
    if "sha256" in columns:
        op.drop_column("media_assets", "sha256")
