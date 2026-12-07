from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "UCENG TECH STUDIO"
    app_env: str = "development"
    database_path: str = "./data/uceng-tech-studio.db"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    @property
    def db_path(self) -> Path:
        path = Path(self.database_path).expanduser()
        return path if path.is_absolute() else Path(__file__).resolve().parents[1] / path

settings = Settings()
