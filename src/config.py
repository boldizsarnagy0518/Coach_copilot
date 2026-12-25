"""Settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal
from pathlib import Path


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["development", "production"] = "development"

    llm_provider: Literal["ollama", "gemini"] = "ollama"

    ollama_base_url: str = "http://127.0.0.1:11434"  # "localhost" is 2 s slower on Windows
    ollama_model: str = "qwen2.5:3b"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    embedding_provider: Literal["ollama", "gemini"] = "ollama"
    ollama_embedding_model: str = "nomic-embed-text"
    gemini_embedding_model: str = "models/gemini-embedding-001"

    demo: bool = False
    # Folder with your own rules/, notes/ and transcripts/
    knowledge_directory: Path = Path("./data")
    chroma_persist_directory: Path = Path("./data/chroma_db")
    duckdb_path: Path = Path("./data/athlete_data.duckdb")

    google_sheets_credentials_path: Path = Path("secrets/credentials.json")

    athlete_pins: str = "{}"

    # Only this computer can open the app. Change it only behind your own protection.
    host: str = "127.0.0.1"
    port: int = 8080
    # Empty: a random secret is created on the first start and kept in .nicegui/
    storage_secret: str = ""

    youtube_channel_url: str = "https://www.youtube.com/@boldinagy"
    youtube_api_key: str | None = None
    youtube_channel_id: str | None = (
        None  # e.g., "UCxxxxxxxx" - can be found in channel URL
    )


settings = Settings()
