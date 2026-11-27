from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    provider: Literal["openai", "gemini", "fixture"] = "fixture"
    openai_api_key: str = ""
    gemini_api_key: str = ""
    gemini_free_tier_confirmed: bool = False
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    chat_model: str = ""
    embedding_model: str = "text-embedding-3-small"
    data_dir: Path = Path("./data")
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    max_distance: float = 0.65
    max_upload_bytes: int = 10 * 1024 * 1024
    max_pages: int = 100
    max_chunks: int = 400
