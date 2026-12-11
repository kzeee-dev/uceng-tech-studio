from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "UCENG TECH STUDIO"
    app_env: str = "development"
    database_path: str = "./data/uceng-tech-studio.db"
    database_url: str = ""
    media_storage_backend: str = "local"
    media_storage_quota_bytes: int = 5 * 1024 * 1024 * 1024
    ai_requests_per_minute: int = 8
    ai_requests_per_day: int = 60
    whisper_requests_per_minute: int = 2
    whisper_requests_per_day: int = 20
    render_requests_per_minute: int = 2
    render_requests_per_day: int = 20
    render_concurrent_jobs_per_user: int = 2
    render_job_timeout_seconds: int = 1800
    tts_requests_per_minute: int = 4
    tts_requests_per_day: int = 40
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_session_token: str = ""
    s3_addressing_style: str = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    whisper_cli: str = ""
    whisper_model_path: str = ""
    whisper_backend: str = "auto"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip().rstrip("/") for origin in self.cors_allowed_origins.split(",") if origin.strip()]
        if "*" in origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must contain exact origins; wildcard is unsafe with credentials.")
        return origins

    @property
    def db_path(self) -> Path:
        path = Path(self.database_path).expanduser()
        return path if path.is_absolute() else Path(__file__).resolve().parents[1] / path


settings = Settings()


def validate_runtime_settings() -> None:
    """Fail closed when a deployment explicitly runs in production mode."""
    if settings.app_env.strip().lower() != "production":
        return

    problems = []
    database_url = settings.database_url.strip()
    if not database_url:
        problems.append("DATABASE_URL must point to managed PostgreSQL")
    elif urlsplit(database_url).scheme not in {
        "postgresql", "postgresql+psycopg", "postgres",
    }:
        problems.append("DATABASE_URL must use PostgreSQL")
    elif parse_qs(urlsplit(database_url).query).get("sslmode", [""])[0].lower() not in {
        "require", "verify-ca", "verify-full",
    }:
        problems.append("DATABASE_URL must require PostgreSQL TLS with sslmode=require or stronger")

    if settings.media_storage_backend.strip().lower() != "s3":
        problems.append("MEDIA_STORAGE_BACKEND must be s3 in production")
    if not settings.s3_bucket.strip():
        problems.append("S3_BUCKET is required in production")
    s3_endpoint = urlsplit(settings.s3_endpoint_url.strip())
    if settings.s3_endpoint_url.strip() and (
        s3_endpoint.scheme != "https" or not s3_endpoint.netloc
    ):
        problems.append("S3_ENDPOINT_URL must be a valid HTTPS URL in production")
    if bool(settings.s3_access_key_id.strip()) != bool(settings.s3_secret_access_key.strip()):
        problems.append("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be configured together")

    supabase = urlsplit(settings.supabase_url.strip())
    if supabase.scheme != "https" or not supabase.netloc:
        problems.append("SUPABASE_URL must be an HTTPS URL")
    if not settings.supabase_anon_key.strip():
        problems.append("SUPABASE_ANON_KEY is required")

    try:
        origins = settings.cors_origins
    except ValueError:
        origins = []
        problems.append("CORS_ALLOWED_ORIGINS must not contain wildcard origins")
    if not origins:
        problems.append("CORS_ALLOWED_ORIGINS must contain at least one exact HTTPS origin")
    elif any(
        "*" in origin
        or urlsplit(origin).scheme != "https"
        or not urlsplit(origin).netloc
        or urlsplit(origin).path
        or urlsplit(origin).query
        or urlsplit(origin).fragment
        or urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}
        for origin in origins
    ):
        problems.append("Every production CORS origin must be an exact public HTTPS origin")

    if os.getenv("MIGRATION_DATABASE_URL", "").strip():
        problems.append("MIGRATION_DATABASE_URL must not be present in the running app environment")

    if any(value <= 0 for value in (
        settings.media_storage_quota_bytes,
        settings.ai_requests_per_minute,
        settings.ai_requests_per_day,
        settings.whisper_requests_per_minute,
        settings.whisper_requests_per_day,
        settings.render_requests_per_minute,
        settings.render_requests_per_day,
        settings.render_concurrent_jobs_per_user,
        settings.render_job_timeout_seconds,
        settings.tts_requests_per_minute,
        settings.tts_requests_per_day,
    )):
        problems.append("Storage, API usage, and render time budgets must all be positive")

    if problems:
        raise RuntimeError("Invalid production configuration: " + "; ".join(problems))



def validate_worker_settings() -> None:
    """Validate only the secrets and durable services required by the render worker."""
    if settings.app_env.strip().lower() != "production":
        return

    problems = []
    database_url = settings.database_url.strip()
    parsed_database_url = urlsplit(database_url)
    if parsed_database_url.scheme not in {
        "postgresql", "postgresql+psycopg", "postgres",
    } or not database_url:
        problems.append("Worker DATABASE_URL must use PostgreSQL")
    elif parse_qs(parsed_database_url.query).get("sslmode", [""])[0].lower() not in {
        "require", "verify-ca", "verify-full",
    }:
        problems.append("Worker DATABASE_URL must require PostgreSQL TLS")

    if settings.media_storage_backend.strip().lower() != "s3":
        problems.append("Worker MEDIA_STORAGE_BACKEND must be s3 in production")
    if not settings.s3_bucket.strip():
        problems.append("Worker S3_BUCKET is required")
    endpoint = urlsplit(settings.s3_endpoint_url.strip())
    if settings.s3_endpoint_url.strip() and (
        endpoint.scheme != "https" or not endpoint.netloc
    ):
        problems.append("Worker S3_ENDPOINT_URL must be a valid HTTPS URL")
    if bool(settings.s3_access_key_id.strip()) != bool(settings.s3_secret_access_key.strip()):
        problems.append("Worker S3 credentials must be configured together")
    if (
        settings.media_storage_quota_bytes <= 0
        or settings.render_concurrent_jobs_per_user <= 0
        or settings.render_job_timeout_seconds <= 0
    ):
        problems.append("Worker media, render concurrency, and render time limits must be positive")
    if os.getenv("MIGRATION_DATABASE_URL", "").strip():
        problems.append("MIGRATION_DATABASE_URL must not be present in the worker environment")

    if problems:
        raise RuntimeError("Invalid production worker configuration: " + "; ".join(problems))
