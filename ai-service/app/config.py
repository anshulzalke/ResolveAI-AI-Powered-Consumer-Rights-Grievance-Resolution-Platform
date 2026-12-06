from functools import lru_cache
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql://resolveai:resolveai_dev_password@localhost:5432/resolveai",
        validation_alias=AliasChoices("DATABASE_URL", "database_url"),
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("REDIS_URL", "redis_url"),
    )
    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "gemini_api_key"),
    )
    internal_service_secret: str = Field(
        default="resolveai-internal-secret-change-in-prod",
        validation_alias=AliasChoices("INTERNAL_SERVICE_SECRET", "internal_service_secret"),
    )
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        validation_alias=AliasChoices("GEMINI_MODEL", "GEMINI_CHAT_MODEL", "gemini_model"),
    )
    embedding_model: str = Field(
        default="gemini-embedding-001",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "GEMINI_EMBEDDING_MODEL", "embedding_model"),
    )
    knowledge_base_dir: str = Field(
        default="",
        validation_alias=AliasChoices("KNOWLEDGE_BASE_DIR", "knowledge_base_dir"),
    )
    cache_ttl_seconds: int = 86400

    def resolve_knowledge_base_dir(self) -> Path:
        """Resolve the knowledge base directory across container and local dev layouts."""
        if self.knowledge_base_dir:
            candidate = Path(self.knowledge_base_dir)
            if candidate.exists():
                return candidate

        app_root = Path(__file__).resolve().parent.parent
        candidates = [
            Path("/app/docs/knowledge-base"),
            app_root / "docs" / "knowledge-base",
            app_root.parent / "docs" / "knowledge-base",
        ]
        for path in candidates:
            if path.exists():
                return path
        return candidates[0]


@lru_cache
def get_settings() -> Settings:
    return Settings()
