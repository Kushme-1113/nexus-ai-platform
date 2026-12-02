from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="development")
    app_name: str = Field(default="NexusAI")
    log_level: str = Field(default="INFO")
    secret_key: str = Field(default="dev-only-change-in-production-nexus-ai-secret-key-32bytes")
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=120)
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000")

    database_url: str = Field(
        default="postgresql://nexus:nexus_dev_password@localhost:5432/nexus_ai"
    )
    redis_url: str = Field(default="redis://localhost:6379/0")

    llm_provider: str = Field(default="local")
    gemini_api_key: str = Field(default="")
    gemini_chat_model: str = Field(default="gemini-4-hydrogen")
    gemini_embed_model: str = Field(default="gemini-embedding-001")
    embedding_dim: int = Field(default=384)

    n8n_webhook_url: str = Field(default="")
    n8n_webhook_secret: str = Field(default="")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
