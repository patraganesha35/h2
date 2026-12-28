from typing import List, Optional, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "MealPass API"
    VERSION: str = "0.12.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "change-this-to-a-secure-random-secret-key-in-production"
    FRONTEND_PUBLIC_URL: str = "http://localhost:5173"
    SCAN_RATE_LIMIT_PER_MINUTE: int = 30
    AUTH_RATE_LIMIT_PER_MINUTE: int = 30
    LOG_FORMAT: str = "pretty"  # pretty | json
    SENTRY_DSN: Optional[str] = None
    ALLOW_SWAGGER_DOCS_IN_PRODUCTION: bool = False
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024

    # Payment Integration (Razorpay Test Mode)
    PAYMENT_PROVIDER: str = "razorpay"
    RAZORPAY_MODE: str = "sandbox_local"  # sandbox_local | razorpay_test_api
    RAZORPAY_KEY_ID: str = "rzp_test_mealpass_dev_001"
    RAZORPAY_KEY_SECRET: str = "rzp_test_secret_change_in_ci"
    RAZORPAY_WEBHOOK_SECRET: str = "rzp_test_webhook_secret_change_in_ci"
    ALLOW_LIVE_PAYMENTS: bool = False

    # Notifications & Background Automation (Phase 10)
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_URL: Optional[str] = None
    ENABLE_BACKGROUND_SCHEDULER: bool = False
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: str = "noreply@mealpass.local"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    SMTP_TIMEOUT_SECONDS: int = 8
    EMAIL_TRANSPORT: str = "log"  # log | smtp | resend
    RESEND_API_KEY: Optional[str] = None
    EMAIL_FROM_ADDRESS: Optional[str] = None
    EMAIL_OTP_LENGTH: int = 6
    EMAIL_OTP_EXPIRE_MINUTES: int = 5
    EMAIL_OTP_RESEND_COOLDOWN_SECONDS: int = 60
    EMAIL_OTP_MAX_ATTEMPTS: int = 5
    EMAIL_OTP_RATE_LIMIT_PER_HOUR: int = 10
    VAPID_PUBLIC_KEY: str = "BMealPassVapidPublicDemoKeyForLocalAndTestUseOnly0001"
    VAPID_PRIVATE_KEY: Optional[str] = None
    VAPID_SUBJECT: str = "mailto:support@mealpass.local"
    WHATSAPP_ENABLED: bool = False  # Deferred optional future channel

    @property
    def redis_connection_url(self) -> str:
        if self.REDIS_URL:
            return self.REDIS_URL
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

    # Authentication & Token Settings
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    REFRESH_COOKIE_NAME: str = "mealpass_refresh_token"
    CSRF_COOKIE_NAME: str = "mealpass_csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    COOKIE_SECURE: Optional[bool] = None
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: Optional[str] = None

    @property
    def is_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.ENVIRONMENT.lower() != "development"

    # PostgreSQL Database
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "mealpass_user"
    POSTGRES_PASSWORD: str = "mealpass_secure_password"
    POSTGRES_DB: str = "mealpass"
    DATABASE_URL: Union[str, None] = None

    @property
    def async_database_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                return "postgresql+asyncpg://" + url[len("postgres://"):]
            if url.startswith("postgresql://"):
                return "postgresql+asyncpg://" + url[len("postgresql://"):]
            return url
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # Synchronous URL for Alembic or tooling if needed
    @property
    def sync_database_url(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                return "postgresql://" + url[len("postgres://"):]
            return url.replace("postgresql+asyncpg://", "postgresql://")
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # CORS
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json
                try:
                    parsed = json.loads(v)
                    if isinstance(parsed, list):
                        return [str(i).strip().rstrip("/") for i in parsed if str(i).strip()]
                except Exception:
                    pass
            return [i.strip().rstrip("/") for i in v.split(",") if i.strip()]
        return [str(i).strip().rstrip("/") for i in v if str(i).strip()]

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    def validate_runtime_security(self) -> List[str]:
        """
        Validate critical production/staging configuration invariants.
        Returns a list of critical violations; never silently permits default secrets
        or accidental live payment credentials.
        """
        env = self.ENVIRONMENT.strip().lower()
        violations: List[str] = []

        if self.ALLOW_LIVE_PAYMENTS and self.RAZORPAY_MODE.strip().lower() == "sandbox_local":
            violations.append(
                "ALLOW_LIVE_PAYMENTS cannot be True while RAZORPAY_MODE is sandbox_local."
            )
        if self.ALLOW_LIVE_PAYMENTS and (
            self.RAZORPAY_KEY_ID.startswith("rzp_test_")
            or "change_in_ci" in self.RAZORPAY_KEY_SECRET
            or "change_in_ci" in self.RAZORPAY_WEBHOOK_SECRET
        ):
            violations.append(
                "ALLOW_LIVE_PAYMENTS=True requires real production keys and non-default secrets."
            )

        if env in {"production", "staging"}:
            if self.async_database_url.strip().lower().startswith("sqlite"):
                violations.append(
                    "SQLite cannot be used outside development; configure PostgreSQL 16."
                )
            if (
                not self.SECRET_KEY
                or "change-this" in self.SECRET_KEY.lower()
                or len(self.SECRET_KEY) < 32
            ):
                violations.append(
                    "SECRET_KEY must be replaced with a cryptographically random 32+ character secret outside development."
                )
            if "change_in_ci" in self.RAZORPAY_WEBHOOK_SECRET:
                violations.append(
                    "RAZORPAY_WEBHOOK_SECRET must be changed from its template default outside development."
                )
            if not self.DATABASE_URL and "mealpass_secure_password" in self.POSTGRES_PASSWORD:
                violations.append(
                    "POSTGRES_PASSWORD must be changed from the local default outside development."
                )
            origins = [str(o).strip() for o in (self.CORS_ORIGINS if isinstance(self.CORS_ORIGINS, list) else [])]
            if "*" in origins:
                violations.append(
                    "CORS_ORIGINS cannot include wildcard '*' outside development when credentials are enabled."
                )
            if env == "production" and self.DEBUG:
                violations.append("DEBUG must be False when ENVIRONMENT=production.")
            if env == "production" and self.COOKIE_SECURE is False:
                violations.append("COOKIE_SECURE cannot be explicitly disabled in production.")

        return violations


settings = Settings()
