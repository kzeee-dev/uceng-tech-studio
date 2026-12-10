"""Add a durable PostgreSQL render queue.

Revision ID: 0003_durable_render_queue
Revises: 0002_postgres_tenant_rls
"""
from alembic import op
from sqlalchemy import text

revision = "0003_durable_render_queue"
down_revision = "0002_postgres_tenant_rls"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("""
        CREATE TABLE render_queue (
            id BIGSERIAL PRIMARY KEY,
            job_id INTEGER NOT NULL,
            user_id UUID NOT NULL,
            queued_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            available_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            claimed_at TIMESTAMPTZ,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            CONSTRAINT render_queue_user_job_key UNIQUE (user_id, job_id),
            CONSTRAINT render_queue_user_job_fk
                FOREIGN KEY (user_id, job_id)
                REFERENCES render_jobs (user_id, id) ON DELETE CASCADE
        )
    """)
    op.create_index(
        "render_queue_available_idx",
        "render_queue",
        ["available_at", "claimed_at", "queued_at"],
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    if bind.execute(text("SELECT 1 FROM render_queue LIMIT 1")).first() is not None:
        raise RuntimeError("Refusing to drop a render queue that still contains jobs.")
    op.drop_index("render_queue_available_idx", table_name="render_queue")
    op.drop_table("render_queue")
