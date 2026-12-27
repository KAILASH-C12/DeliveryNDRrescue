from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    app_name: str = Field(default="Dellivery NDR Rescue Intelligence", alias="APP_NAME")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    secret_key: str = Field(default="dev-only-secret-change-in-production", alias="SECRET_KEY")
    pii_encryption_key: str = Field(default="", alias="PII_ENCRYPTION_KEY")
    allowed_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="ALLOWED_ORIGINS",
    )

    enable_eval_endpoints: bool = Field(default=True, alias="ENABLE_EVAL_ENDPOINTS")

    database_url: str = Field(
        default="sqlite:///./dellivery_ndr.db",
        alias="DATABASE_URL",
    )

    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    celery_broker_url: str = Field(default="redis://localhost:6379/0", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(default="redis://localhost:6379/1", alias="CELERY_RESULT_BACKEND")

    tms_base_url: str = Field(
        default="https://d2fx6o52qv8n2b.cloudfront.net",
        alias="TMS_BASE_URL",
    )
    tms_api_key: str = Field(default="", alias="TMS_API_KEY")
    tms_rate_limit_per_minute: int = Field(default=28, alias="TMS_RATE_LIMIT_PER_MINUTE")
    tms_timeout_seconds: float = Field(default=12.0, alias="TMS_TIMEOUT_SECONDS")
    tms_max_retries: int = Field(default=4, alias="TMS_MAX_RETRIES")

    llm_provider: str = Field(default="deterministic", alias="LLM_PROVIDER")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model: str = Field(default="claude-3-5-haiku-latest", alias="ANTHROPIC_MODEL")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_MODEL")

    default_rto_cost_inr: float = Field(default=175.0, alias="DEFAULT_RTO_COST_INR")
    reminder_delay_minutes: int = Field(default=30, alias="REMINDER_DELAY_MINUTES")
    operations_api_key: str = Field(default="", alias="OPERATIONS_API_KEY")
    operations_admin_username: str = Field(default="ops@dellivery.local", alias="OPERATIONS_ADMIN_USERNAME")
    operations_admin_password: str = Field(default="dellivery-ops-dev", alias="OPERATIONS_ADMIN_PASSWORD")
    auth_required: bool = Field(default=False, alias="AUTH_REQUIRED")
    webhook_secret: str = Field(default="", alias="WEBHOOK_SECRET")
    http_rate_limit_per_minute: int = Field(default=120, alias="HTTP_RATE_LIMIT_PER_MINUTE")

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
