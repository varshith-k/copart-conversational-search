"""Application settings.

Every value has a working default so the project runs with no configuration:
no API key, no environment file, no external services.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COPART_", env_file=".env", extra="ignore"
    )

    database_path: Path = Field(default=Path("data/inventory.db"))
    default_page_size: int = Field(default=12, ge=1, le=100)
    max_page_size: int = Field(default=100, ge=1, le=500)

    # LLM extraction is opt-in.  Unset, the app uses the rule-based extractor.
    llm_provider: str | None = None
    anthropic_api_key: str | None = None
    llm_model: str = "claude-sonnet-5"
    llm_timeout_seconds: float = Field(default=12.0, gt=0)

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    @field_validator("database_path")
    @classmethod
    def _resolve_relative_to_backend(cls, value: Path) -> Path:
        return value if value.is_absolute() else BACKEND_ROOT / value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_provider and self.anthropic_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
