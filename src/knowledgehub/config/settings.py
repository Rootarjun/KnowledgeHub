from pathlib import Path

from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    google_api_key: str
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    embedding_model: str = "gemini-embedding-001"
    chroma_path: str = "storage/chroma_db"
    collection_name: str = "knowledgehub_claims"
    chunk_size: int = 900
    chunk_overlap: int = 100
    compression_model: str = "gemma-4-26b-a4b-it"
    qa_prompt_token_threshold: int = 6000
    # app_user_id: str = ""
    # app_user_role: str =""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def chroma_directory(self) -> Path:
        return PROJECT_ROOT / self.chroma_path

    @property
    def raw_data_directory(self) -> Path:
        return PROJECT_ROOT / "data" / "raw"


def get_settings() -> Settings:
    file_key = dotenv_values(PROJECT_ROOT / ".env").get("GOOGLE_API_KEY")
    return Settings(google_api_key=file_key) if file_key else Settings()
