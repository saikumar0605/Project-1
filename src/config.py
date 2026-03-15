"""
Application configuration using Pydantic Settings.
Loads from environment variables and .env file.
"""

from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the Document Processor application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    # --- Database (SQLite) ---
    database_url: str = "sqlite+aiosqlite:///./data/docprocessor.db"
    database_url_sync: str = "sqlite:///./data/docprocessor.db"

    # --- Groq LLM Backend ---
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    # --- File Storage ---
    upload_dir: str = "./uploads"
    data_dir: str = "./data"

    # --- LLM Settings ---
    max_seq_length: int = 4096
    max_input_tokens: int = 12000
    extraction_temperature: float = 0.0

    # --- Server ---
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000

    # --- Authentication ---
    api_key: str = ""
    api_key_enabled: bool = False
    cors_allowed_origins: str = "*"

    # --- Task Queue (arq + Redis, optional) ---
    redis_url: str = "redis://localhost:6379"
    task_queue_enabled: bool = False
    task_max_retries: int = 3

    @property
    def upload_path(self) -> Path:
        """Get the upload directory as a Path, creating it if needed."""
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def data_path(self) -> Path:
        """Get the data directory (for SQLite DB) as a Path, creating it if needed."""
        path = Path(self.data_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton — call this throughout the app."""
    return Settings()