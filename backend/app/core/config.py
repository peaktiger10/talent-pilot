from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    APP_NAME: str = "才舵（TalentPilot）"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    API_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite+aiosqlite:///./data/hr_workbench.db"

    QUEUE_MODE: str = "local"  # local | redis
    REDIS_URL: str = "redis://localhost:6379/0"

    STORAGE_MODE: str = "local"  # local | s3
    LOCAL_STORAGE_DIR: str = "./data/storage"
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET: str = "hr-workbench"

    AI_PROVIDER: str = "mock"  # mock | deepseek | openai
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com/v1"
    DEEPSEEK_MODEL: str = "deepseek-chat"

    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_ASR_MODEL: str = "whisper-1"

    MAX_BATCH_RESUMES: int = 50
    MAX_RESUME_SIZE_MB: int = 20
    MAX_AUDIO_SIZE_MB: int = 200

    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    model_config = SettingsConfigDict(
        env_file=(str(ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.STORAGE_MODE == "local":
        Path(settings.LOCAL_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    if settings.DATABASE_URL.startswith("sqlite"):
        Path("./data").mkdir(parents=True, exist_ok=True)
    return settings
