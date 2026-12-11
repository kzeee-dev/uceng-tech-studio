from sqlalchemy import create_engine, inspect

from app.db_schema import LEGACY_TABLE_NAMES, metadata


def test_legacy_metadata_creates_expected_sqlite_tables():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        metadata.create_all(engine)
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) == LEGACY_TABLE_NAMES
        assert {column["name"] for column in inspector.get_columns("media_assets")} == {
            "id", "original_name", "stored_name", "media_type", "mime_type",
            "size_bytes", "upload_status", "sha256", "created_at",
        }
        assert inspector.get_foreign_keys("visual_asset_items")[0]["constrained_columns"] == ["plan_id"]
        assert inspector.get_foreign_keys("production_qa_reviews")[0]["constrained_columns"] == ["plan_id"]
    finally:
        engine.dispose()


def test_legacy_metadata_keeps_sqlite_autoincrement_tables():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        metadata.create_all(engine)
        with engine.begin() as connection:
            first = connection.exec_driver_sql(
                "INSERT INTO generated_scripts (title, topic, content_format, duration_seconds, tone, script_text) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("one", "topic", "youtube_short", 30, "plain", "script"),
            )
            assert first.lastrowid == 1
            connection.exec_driver_sql("DELETE FROM generated_scripts WHERE id = ?", (1,))
            second = connection.exec_driver_sql(
                "INSERT INTO generated_scripts (title, topic, content_format, duration_seconds, tone, script_text) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                ("two", "topic", "youtube_short", 30, "plain", "script"),
            )
            assert second.lastrowid == 2
    finally:
        engine.dispose()


def test_metadata_matches_existing_sqlite_initializer(tmp_path, monkeypatch):
    from app.config import settings
    from app.database import active_database_path, initialize_database

    monkeypatch.setattr(settings, "database_path", str(tmp_path / "owner.db"))
    initialize_database()
    engine = create_engine(f"sqlite+pysqlite:///{active_database_path()}")
    try:
        inspector = inspect(engine)
        assert set(inspector.get_table_names()) - {"api_rate_limits"} == LEGACY_TABLE_NAMES
        for table_name in LEGACY_TABLE_NAMES:
            legacy_columns = [column["name"] for column in inspector.get_columns(table_name)]
            metadata_columns = list(metadata.tables[table_name].columns.keys())
            assert legacy_columns == metadata_columns, table_name
    finally:
        engine.dispose()
