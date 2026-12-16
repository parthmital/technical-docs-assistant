from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    openai_api_key: SecretStr | None = None
    docs_chat_model: str = "gpt-4o-mini"
    docs_embedding_model: str = "text-embedding-3-small"
    docs_db_path: Path = Path("data/assistant.sqlite3")
    docs_top_k: int = Field(default=5, ge=1, le=12)
    docs_max_retries: int = Field(default=2, ge=0, le=3)
