import json
import logging
from typing import Any, Dict, Literal, Optional

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    DATABASE_URL: Optional[str] = None
    SECRET_KEY: str
    JWT_SECRET: str

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    OTP_LENGTH: int = 6
    OTP_EXPIRE_MINUTES: int = 10

    CLOUDINARY_CLOUD_NAME: str 
    CLOUDINARY_API_KEY: str
    CLOUDINARY_API_SECRET: str 
    CLOUDINARY_URL: str | None = None

    FACE_API_SECRET: str 
    FACE_API_KEY: str 

    PAYSTACK_SECRET_KEY: str = ""
    PAYSTACK_PUBLIC_KEY: str = ""
    PAYSTACK_TEST_MODE_ONLY: bool = True
    PAYSTACK_PAYOUTS_ENABLED: bool = False

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    RAZORPAY_TEST_MODE_ONLY: bool = True

    ALLOWED_CALLBACK_DOMAINS: list[str] = Field(default_factory=list)
    CORS_ORIGINS: list[str] = Field(default_factory=list)
    ALLOWED_HOSTS: list[str] = Field(default_factory=list)

    ENVIRONMENT: Literal["dev", "staging", "prod"] = "dev"
    SQLALCHEMY_ECHO: bool = False

    # In-process request throttling (per client IP, per worker). Set TRUST_PROXY_HEADERS
    # only when exactly one trusted reverse proxy sets X-Forwarded-For.
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT_PER_MINUTE: int = Field(default=300, ge=1)
    RATE_LIMIT_AUTH_PER_MINUTE: int = Field(default=20, ge=1)
    TRUST_PROXY_HEADERS: bool = False

    SUBSCRIPTION_PENDING_THRESHOLD_HOURS: int = 24

    FIREBASE_CREDENTIALS: Optional[str] = None

    # Email (SMTP) - used to send verification codes
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM: Optional[str] = None

    # Email (Brevo HTTPS API)
    BREVO_API_KEY: Optional[str] = None
    EMAIL_FROM: Optional[str] = None

    # Set to true in .env once verification emails are working
    REQUIRE_EMAIL_VERIFICATION: bool = False

    # Optional OpenAI-compatible endpoint. Fitness AI remains unavailable until
    # both the base URL and model are configured.
    AI_API_BASE_URL: Optional[str] = None
    AI_API_KEY: Optional[SecretStr] = None
    AI_MODEL: Optional[str] = None
    AI_TIMEOUT_SECONDS: int = Field(default=30, ge=1, le=120)

    @property
    def ai_configured(self) -> bool:
        return bool(
            self.AI_API_BASE_URL
            and self.AI_API_BASE_URL.strip()
            and self.AI_MODEL
            and self.AI_MODEL.strip()
        )

    @property
    def firebase_credentials_dict(self) -> Optional[Dict[str, Any]]:
        """Parse the raw JSON string into a dictionary"""
        if not self.FIREBASE_CREDENTIALS:
            return None
        try:
            return json.loads(self.FIREBASE_CREDENTIALS)
        except json.JSONDecodeError as e:
            logger.warning("Failed to parse FIREBASE_CREDENTIALS JSON", exc_info=True)
            return None


    @field_validator("ALLOWED_CALLBACK_DOMAINS", "CORS_ORIGINS", "ALLOWED_HOSTS", mode="before")
    @classmethod
    def parse_domains(cls, v):
        if isinstance(v, str):
            value = v.strip()
            if not value:
                return []
            if value.startswith("["):
                return json.loads(value)
            return [item.strip() for item in value.split(",") if item.strip()]
        return v

    @model_validator(mode="after")
    def validate_deployment_settings(self):
        if self.ENVIRONMENT == "prod":
            database_url = (self.DATABASE_URL or "").strip().lower()
            if not database_url.startswith(
                ("postgres://", "postgresql://", "postgresql+psycopg://")
            ):
                raise ValueError("Production requires a PostgreSQL DATABASE_URL.")
            if not self.CORS_ORIGINS or not self.ALLOWED_HOSTS:
                raise ValueError("Production requires explicit CORS_ORIGINS and ALLOWED_HOSTS.")
            if "*" in self.CORS_ORIGINS or "*" in self.ALLOWED_HOSTS or "*" in self.ALLOWED_CALLBACK_DOMAINS:
                raise ValueError("Wildcard origins and hosts are not allowed in production.")
        else:
            if not self.CORS_ORIGINS:
                self.CORS_ORIGINS = [
                    "http://127.0.0.1:8000",
                    "http://localhost:8000",
                    "http://127.0.0.1:5500",
                    "http://localhost:5500",
                ]
            if not self.ALLOWED_HOSTS:
                self.ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
        return self

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True)

settings = Settings()
