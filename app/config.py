"""Application configuration powered by Pydantic Settings."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List
import secrets

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed application settings loaded from environment and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "AgriMandi Intelligence"
    APP_SUBTITLE: str = "Agricultural Mandi Price Volatility & Arbitrage Analyzer"
    APP_TAGLINE: str = "Smarter Markets. Better Decisions."
    APP_ENV: str = "development"
    DEBUG: bool = False
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Security
    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_hex(32))
    SESSION_COOKIE_NAME: str = "agrimandi_session"
    SESSION_MAX_AGE_SECONDS: int = 28800  # 8 hours
    SESSION_COOKIE_SECURE: bool = False
    SESSION_COOKIE_SAMESITE: str = "lax"
    ALLOWED_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:8000"
    CSRF_COOKIE_NAME: str = "agrimandi_csrf"
    PASSWORD_MIN_LENGTH: int = 8
    PASSWORD_RESET_TTL_SECONDS: int = 1800  # 30 minutes
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 300

    # Database
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'app.db').as_posix()}"

    # Data Mode & Scheduler
    DEMO_MODE: bool = True
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_CRON_HOUR: int = 18
    SCHEDULER_CRON_MINUTE: int = 0
    TIMEZONE: str = "Asia/Kolkata"

    # Upload Limits
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10 MB
    MAX_UPLOAD_ROWS: int = 50000
    MAX_UPLOAD_COLS: int = 40

    # External APIs (optional)
    DATA_GOV_API_KEY: str = ""
    DATA_GOV_RESOURCE_ID: str = ""
    CEDA_API_KEY: str = ""
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    OUTBOUND_TIMEOUT_SECONDS: int = 12
    OUTBOUND_MAX_BYTES: int = 15 * 1024 * 1024

    # Optional SMTP
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    # Optional Administrator Bootstrap (for cloud hosts without interactive Shell)
    ADMIN_USERNAME: str = ""
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_FULL_NAME: str = "System Administrator"

    # Project-defined analytical thresholds (configurable, not official standards)
    ARBITRAGE_THRESHOLD_PCT: float = 12.0
    VOLATILITY_LOW_PCT: float = 5.0
    VOLATILITY_HIGH_PCT: float = 15.0

    @field_validator("SECRET_KEY")
    @classmethod
    def ensure_valid_secret(cls, value: str) -> str:
        if not value or value.startswith("CHANGE_ME") or len(value) < 32:
            return secrets.token_hex(32)
        return value

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql://" + value[len("postgres://") :]
        return value

    @property
    def allowed_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
        render_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url and render_url not in origins:
            origins.append(render_url)
        return origins

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    # Directory paths
    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    @property
    def data_dir(self) -> Path:
        return BASE_DIR / "data"

    @property
    def raw_demo_dir(self) -> Path:
        return self.data_dir / "raw" / "demo"

    @property
    def raw_real_dir(self) -> Path:
        return self.data_dir / "raw" / "real"

    @property
    def processed_demo_dir(self) -> Path:
        return self.data_dir / "processed" / "demo"

    @property
    def processed_real_dir(self) -> Path:
        return self.data_dir / "processed" / "real"

    @property
    def sample_dir(self) -> Path:
        return self.data_dir / "sample"

    @property
    def historical_dir(self) -> Path:
        return self.data_dir / "historical"

    @property
    def rejected_dir(self) -> Path:
        return self.data_dir / "rejected"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def model_artifacts_dir(self) -> Path:
        return self.data_dir / "model_artifacts"

    @property
    def metadata_dir(self) -> Path:
        return self.data_dir / "metadata"

    @property
    def logs_dir(self) -> Path:
        return BASE_DIR / "logs"

    def ensure_directories(self) -> None:
        """Create required application runtime directories if absent."""
        dirs = [
            self.data_dir,
            self.raw_demo_dir,
            self.raw_real_dir,
            self.processed_demo_dir,
            self.processed_real_dir,
            self.sample_dir,
            self.historical_dir,
            self.rejected_dir,
            self.exports_dir,
            self.backups_dir,
            self.uploads_dir,
            self.model_artifacts_dir,
            self.metadata_dir,
            self.logs_dir,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
