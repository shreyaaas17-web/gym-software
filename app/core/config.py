import json
import logging
from typing_extensions import Optional
from pydantic import Field, SecretStr, field_validator
from pydantic_settings  import BaseSettings
from typing import Any, Dict, Literal

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./gym_local.db"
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

    PAYSTACK_SECRET_KEY: str
    PAYSTACK_PUBLIC_KEY: str

    ALLOWED_CALLBACK_DOMAINS: list[str] = []

    ENVIRONMENT: Literal["dev", "prod"] = "dev"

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


    @field_validator("ALLOWED_CALLBACK_DOMAINS", mode="before")
    @classmethod
    def parse_domains(cls, v):
        if isinstance(v, str):
            return json.loads(v)
        return v

    class Config:
        env_file = ".env"

settings = Settings()
