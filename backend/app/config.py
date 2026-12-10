from pathlib import Path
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
