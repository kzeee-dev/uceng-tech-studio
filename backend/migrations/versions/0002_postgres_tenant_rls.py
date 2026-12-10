"""Add tenant ownership columns, composite relationships, and forced RLS.

Revision ID: 0002_postgres_tenant_rls
Revises: 0001_legacy_schema
"""
from alembic import op
from sqlalchemy import text

revision = "0002_postgres_tenant_rls"
down_revision = "0001_legacy_schema"
branch_labels = None
depends_on = None

TABLES = (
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
)


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        # Per-account SQLite files already provide the isolation boundary.
        return

    for table in TABLES:
        bind.execute(text(f"""
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM {table} LIMIT 1) THEN
                    RAISE EXCEPTION 'Refusing tenant-RLS migration: table {table} is not empty; use the approved owner-data migration procedure.';
                END IF;
            END $$;
        """))
        op.execute(
            f"ALTER TABLE {table} ADD COLUMN user_id UUID NOT NULL "
            "DEFAULT nullif(current_setting('app.current_user_id', true), '')::uuid"
        )
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN user_id SET DEFAULT "
            "nullif(current_setting('app.current_user_id', true), '')::uuid"
        )
        if table != "channel_identity":
            op.create_unique_constraint(
                f"{table}_user_id_id_key", table, ["user_id", "id"]
            )

    # The channel identity singleton is one row per tenant, not one row globally.
    op.drop_constraint("channel_identity_pkey", "channel_identity", type_="primary")
    op.create_primary_key(
        "channel_identity_pkey", "channel_identity", ["user_id", "id"]
    )

    # Strengthen logical parent/child links with tenant-aware composite FKs.
    op.create_foreign_key(
        "storyboards_user_script_fk", "storyboards", "generated_scripts",
        ["user_id", "script_id"], ["user_id", "id"],
    )
    op.create_foreign_key(
        "render_jobs_user_source_media_fk", "render_jobs", "media_assets",
        ["user_id", "source_media_id"], ["user_id", "id"],
    )
    op.create_foreign_key(
        "render_jobs_user_output_media_fk", "render_jobs", "media_assets",
        ["user_id", "output_media_id"], ["user_id", "id"],
    )
    op.create_foreign_key(
        "publishing_packs_user_script_fk", "publishing_packs", "generated_scripts",
        ["user_id", "script_id"], ["user_id", "id"],
    )
    op.drop_constraint(
        "visual_asset_items_plan_id_fkey", "visual_asset_items", type_="foreignkey"
    )
    op.create_foreign_key(
        "visual_asset_items_user_plan_fk", "visual_asset_items", "visual_asset_plans",
        ["user_id", "plan_id"], ["user_id", "id"], ondelete="CASCADE",
    )
    op.drop_constraint(
        "production_qa_reviews_plan_id_fkey", "production_qa_reviews", type_="foreignkey"
    )
    op.create_foreign_key(
        "production_qa_reviews_user_plan_fk", "production_qa_reviews", "visual_asset_plans",
        ["user_id", "plan_id"], ["user_id", "id"], ondelete="CASCADE",
    )

    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            CREATE POLICY tenant_isolation ON {table}
            USING (user_id = nullif(current_setting('app.current_user_id', true), '')::uuid)
            WITH CHECK (user_id = nullif(current_setting('app.current_user_id', true), '')::uuid)
        """)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in TABLES:
        if bind.execute(text(f"SELECT 1 FROM {table} LIMIT 1")).first() is not None:
            raise RuntimeError(
                "Refusing to remove tenant ownership from non-empty PostgreSQL tables."
            )

    for table in TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_constraint("storyboards_user_script_fk", "storyboards", type_="foreignkey")
    op.drop_constraint("render_jobs_user_source_media_fk", "render_jobs", type_="foreignkey")
    op.drop_constraint("render_jobs_user_output_media_fk", "render_jobs", type_="foreignkey")
    op.drop_constraint("publishing_packs_user_script_fk", "publishing_packs", type_="foreignkey")
    op.drop_constraint("visual_asset_items_user_plan_fk", "visual_asset_items", type_="foreignkey")
    op.create_foreign_key(
        "visual_asset_items_plan_id_fkey", "visual_asset_items", "visual_asset_plans",
        ["plan_id"], ["id"], ondelete="CASCADE",
    )
    op.drop_constraint("production_qa_reviews_user_plan_fk", "production_qa_reviews", type_="foreignkey")
    op.create_foreign_key(
        "production_qa_reviews_plan_id_fkey", "production_qa_reviews", "visual_asset_plans",
        ["plan_id"], ["id"], ondelete="CASCADE",
    )

    op.drop_constraint("channel_identity_pkey", "channel_identity", type_="primary")
    op.create_primary_key("channel_identity_pkey", "channel_identity", ["id"])

    for table in reversed(TABLES):
        if table != "channel_identity":
            op.drop_constraint(f"{table}_user_id_id_key", table, type_="unique")
        op.drop_column(table, "user_id")
