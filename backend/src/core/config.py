from pathlib import Path
from typing import Literal, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "DabbaDrop API"
    APP_ENV: Literal["development", "staging", "production"] = "development"

    # Database (SQLite local default; swap to postgresql+asyncpg://... for Postgres)
    DATABASE_URL: str = "sqlite+aiosqlite:///./dabbadrop.db"
    DATABASE_URL_UNPOOLED: Optional[str] = None
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_RECYCLE_SECONDS: int = 1800

    # Auth & JWT
    JWT_SECRET_KEY: str = Field(
        default="dabbadrop-dev-secret-key-change-in-production-32bytes",
        validation_alias=AliasChoices("JWT_SECRET_KEY", "JWT_SECRET"),
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REFRESH_COOKIE_NAME: str = "dabbadrop_refresh_token"
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_DOMAIN: Optional[str] = None
    OTP_TTL_SECONDS: int = 300
    OTP_MAX_ATTEMPTS: int = 5

    @field_validator("DATABASE_URL", "DATABASE_URL_UNPOOLED")
    @classmethod
    def normalize_postgres_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        url = v.strip()
        if not url:
            return None
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]

        if "asyncpg" in url:
            parts = urlsplit(url)
            new_query = []
            for k, val in parse_qsl(parts.query, keep_blank_values=True):
                if k == "channel_binding":
                    continue
                if k == "sslmode":
                    new_query.append(("ssl", val))
                else:
                    new_query.append((k, val))
            url = urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(new_query), parts.fragment)
            )
        return url

    # External Notification / OTP Providers (optional; dev falls back to structured log)
    RESEND_API_KEY: Optional[str] = None
    RESEND_FROM_EMAIL: str = "alerts@dabbadrop.in"
    MSG91_AUTH_KEY: Optional[str] = None
    MSG91_TEMPLATE_ID: Optional[str] = None
    WHATSAPP_WEBHOOK_URL: Optional[str] = None

    # Rate Limiting (Redis in production; in-memory fallback when unset)
    REDIS_URL: Optional[str] = None
    RATE_LIMIT_ENABLED: bool = True

    # Media & Object Storage (local fallback or Cloudflare R2 / AWS S3)
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    UPLOAD_DIR: Path = Path(__file__).resolve().parent.parent.parent / "uploads"
    PRIVATE_UPLOAD_DIR: Path = Path(__file__).resolve().parent.parent.parent / "private_uploads"
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MB
    S3_ENDPOINT_URL: Optional[str] = None
    S3_BUCKET: str = "dabbadrop-media"
    MEDIA_PUBLIC_BUCKET: Optional[str] = None
    MEDIA_PRIVATE_BUCKET: str = "dabbadrop-private-vault"
    S3_REGION: str = "auto"
    S3_ACCESS_KEY_ID: Optional[str] = None
    S3_SECRET_ACCESS_KEY: Optional[str] = None
    MEDIA_CDN_BASE_URL: Optional[str] = None
    PRESIGN_EXPIRY_SECONDS: int = 300

    # Phase 3: Razorpay UPI, Partner Verification (Sandbox/Surepass) & DigiLocker
    RAZORPAY_KEY_ID: Optional[str] = None
    RAZORPAY_KEY_SECRET: Optional[str] = None
    RAZORPAY_WEBHOOK_SECRET: str = "dabbadrop_dev_webhook_secret"

    VERIFICATION_PROVIDER: Literal["mock", "sandbox", "surepass"] = "mock"
    VERIFICATION_API_KEY: Optional[str] = None
    VERIFICATION_API_SECRET: Optional[str] = None
    VERIFICATION_CACHE_TTL_SECONDS: int = 86400

    DIGILOCKER_CLIENT_ID: Optional[str] = None
    DIGILOCKER_CLIENT_SECRET: Optional[str] = None
    DIGILOCKER_REDIRECT_URI: str = "http://localhost:5173/kyc/digilocker/callback"

    # Phase 4: Observability & DPDP/FSSAI Compliance
    SENTRY_DSN: Optional[str] = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    PRIVACY_POLICY_VERSION: str = "2025.1-dpdp"
    FSSAI_HYGIENE_VERSION: str = "2019.1-ifsa"

    # CORS (override in production with exact frontend origin)
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    ENABLE_AUTO_EXPIRY_WORKER: bool = True
    EXPIRY_CHECK_INTERVAL_SECONDS: int = 30

    @field_validator("CORS_ORIGINS")
    @classmethod
    def reject_wildcard_cors(cls, v: list[str]) -> list[str]:
        if "*" in v:
            raise ValueError("Wildcard '*' CORS origin is not allowed with credentialed requests.")
        return v

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings.PRIVATE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
