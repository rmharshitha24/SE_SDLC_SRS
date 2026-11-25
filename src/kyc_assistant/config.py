from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    llm_provider: str = "ollama"
    llm_model: str = "qwen3:0.6b"
    openai_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    audit_log_path: Path = Path("data/audit/events.jsonl")
    chroma_path: Path = Path("data/chroma")


@lru_cache
def get_settings() -> Settings:
    return Settings()
