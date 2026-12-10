"""Add persistent tenant-scoped API usage limits.

Revision ID: 0005_api_rate_limits
Revises: 0004_render_audio_reference
"""
from alembic import op

revision = "0005_api_rate_limits"
down_revision = "0004_render_audio_reference"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("""
        CREATE TABLE api_rate_limits (
            user_id UUID NOT NULL,
            bucket_key TEXT NOT NULL,
            window_id BIGINT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, bucket_key, window_id)
        )
    """)
    op.execute("ALTER TABLE api_rate_limits ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE api_rate_limits FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON api_rate_limits
        USING (user_id = nullif(current_setting('app.current_user_id', true), '')::uuid)
        WITH CHECK (user_id = nullif(current_setting('app.current_user_id', true), '')::uuid)
    """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON api_rate_limits")
    op.execute("DROP TABLE api_rate_limits")
