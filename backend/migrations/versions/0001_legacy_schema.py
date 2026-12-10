"""Create the legacy SQLite schema from SQLAlchemy Core metadata.

Revision ID: 0001_legacy_schema
Revises:
Create Date: 2026-12-10
"""
from alembic import op

from app.db_schema import metadata

revision = "0001_legacy_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    metadata.create_all(bind=op.get_bind())


def downgrade():
    metadata.drop_all(bind=op.get_bind())
