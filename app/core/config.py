from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_version: str = "1.0.0"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://user:pass@localhost:5432/fingerprint_db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # AcoustID
    acoustid_api_key: str
    acoustid_api_url: str = "https://api.acoustid.org/v2/lookup"

    # MusicBrainz
    musicbrainz_api_url: str = "https://musicbrainz.org/ws/2"
    musicbrainz_user_agent: str  # required by MusicBrainz policy

    # CORS — set CORS_ORIGINS='["https://example.com"]' in env for production
    cors_origins: list[str] = ["*"]

    # Rate limiting — AcoustID free tier: 3 req/s
    rate_limit_requests: int = 3
    rate_limit_window: int = 1

    # Audio processing
    max_file_size_mb: int = 25
    allowed_audio_formats: list[str] = [
        "audio/mpeg",
        "audio/wav",
        "audio/ogg",
        "audio/flac",
        "audio/mp4",
    ]

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"


settings = Settings()
