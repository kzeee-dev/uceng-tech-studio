import pytest

from app.config import settings, validate_runtime_settings, validate_worker_settings
from app import render_worker
from app import main


def _configure_valid_production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "database_url", "postgresql+psycopg://app:secret@db.example.invalid/app?sslmode=require")
    monkeypatch.setattr(settings, "media_storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "uceng-private-media")
    monkeypatch.setattr(settings, "supabase_url", "https://project.supabase.co")
    monkeypatch.setattr(settings, "supabase_anon_key", "public-anon-key")
    monkeypatch.setattr(settings, "cors_allowed_origins", "https://studio.example.com")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)


def test_production_configuration_accepts_postgres_private_storage_and_https(monkeypatch):
    _configure_valid_production(monkeypatch)
    validate_runtime_settings()


def test_production_configuration_rejects_sqlite_or_local_media(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "media_storage_backend", "local")
    with pytest.raises(RuntimeError, match="DATABASE_URL.*MEDIA_STORAGE_BACKEND"):
        validate_runtime_settings()


def test_production_configuration_rejects_http_wildcard_and_local_origins(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "cors_allowed_origins", "http://studio.example.com")
    with pytest.raises(RuntimeError, match="exact public HTTPS"):
        validate_runtime_settings()

    monkeypatch.setattr(settings, "cors_allowed_origins", "*")
    with pytest.raises(RuntimeError, match="wildcard"):
        validate_runtime_settings()


def test_production_configuration_rejects_migration_owner_credentials(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql://migration:secret@db.example.invalid/app")
    with pytest.raises(RuntimeError, match="MIGRATION_DATABASE_URL"):
        validate_runtime_settings()


def test_development_configuration_keeps_local_defaults(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "media_storage_backend", "local")
    validate_runtime_settings()



def test_production_configuration_rejects_partial_s3_credentials(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "s3_access_key_id", "access-only")
    monkeypatch.setattr(settings, "s3_secret_access_key", "")
    with pytest.raises(RuntimeError, match="S3_ACCESS_KEY_ID"):
        validate_runtime_settings()



def test_production_configuration_rejects_insecure_custom_s3_endpoint(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "s3_endpoint_url", "http://storage.example.invalid")
    with pytest.raises(RuntimeError, match="S3_ENDPOINT_URL.*HTTPS"):
        validate_runtime_settings()



def test_production_configuration_rejects_postgres_without_tls(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "database_url", "postgresql+psycopg://app:secret@db.example.invalid/app")
    with pytest.raises(RuntimeError, match="PostgreSQL TLS"):
        validate_runtime_settings()



def test_production_configuration_rejects_wildcard_subdomain_origin(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "cors_allowed_origins", "https://*.example.com")
    with pytest.raises(RuntimeError, match="exact public HTTPS"):
        validate_runtime_settings()



def test_api_startup_invokes_production_configuration_guard(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "database_url", "")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        main.startup()



def test_production_configuration_rejects_malformed_https_s3_endpoint(monkeypatch):
    _configure_valid_production(monkeypatch)
    monkeypatch.setattr(settings, "s3_endpoint_url", "https:")
    with pytest.raises(RuntimeError, match="S3_ENDPOINT_URL"):
        validate_runtime_settings()



def _configure_valid_worker(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "database_url", "postgresql+psycopg://worker:secret@db.example.invalid/app?sslmode=require")
    monkeypatch.setattr(settings, "media_storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "uceng-private-media")
    monkeypatch.setattr(settings, "s3_endpoint_url", "")
    monkeypatch.setattr(settings, "s3_access_key_id", "")
    monkeypatch.setattr(settings, "s3_secret_access_key", "")
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)


def test_worker_production_configuration_does_not_require_browser_auth_or_cors(monkeypatch):
    _configure_valid_worker(monkeypatch)
    monkeypatch.setattr(settings, "supabase_url", "")
    monkeypatch.setattr(settings, "supabase_anon_key", "")
    monkeypatch.setattr(settings, "cors_allowed_origins", "")
    validate_worker_settings()


def test_worker_production_configuration_rejects_local_storage(monkeypatch):
    _configure_valid_worker(monkeypatch)
    monkeypatch.setattr(settings, "media_storage_backend", "local")
    with pytest.raises(RuntimeError, match="MEDIA_STORAGE_BACKEND"):
        validate_worker_settings()


def test_worker_entrypoint_invokes_production_guard(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "database_url", "")
    with pytest.raises(RuntimeError, match="Worker DATABASE_URL"):
        render_worker.run_forever()



def test_api_startup_checks_runtime_database_role_after_config_validation(monkeypatch):
    _configure_valid_production(monkeypatch)
    calls = []
    monkeypatch.setattr(main, "initialize_database", lambda: None)
    monkeypatch.setattr(main, "verify_postgres_runtime_role", lambda: calls.append("verified"))
    main.startup()
    assert calls == ["verified"]


def test_worker_entrypoint_checks_runtime_database_role_before_processing(monkeypatch):
    _configure_valid_worker(monkeypatch)
    calls = []
    monkeypatch.setattr(render_worker, "verify_postgres_runtime_role", lambda: calls.append("verified"))

    def stop_after_start():
        raise KeyboardInterrupt

    monkeypatch.setattr(render_worker, "process_next_render_job", stop_after_start)
    render_worker.run_forever()
    assert calls == ["verified"]
\n\n\ndef test_production_configuration_rejects_nonpositive_render_time_budget(monkeypatch):\n    _configure_valid_production(monkeypatch)\n    monkeypatch.setattr(settings, "render_job_timeout_seconds", 0)\n    with pytest.raises(RuntimeError, match="render time budgets"):\n        validate_runtime_settings()\n\n\ndef test_worker_production_configuration_rejects_nonpositive_render_time_budget(monkeypatch):\n    _configure_valid_worker(monkeypatch)\n    monkeypatch.setattr(settings, "render_job_timeout_seconds", 0)\n    with pytest.raises(RuntimeError, match="render time limits"):\n        validate_worker_settings()\n