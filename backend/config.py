"""Central settings. C# comparison: IOptions<AppSettings> bound from appsettings.json + env vars."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    default_provider: str = "local"  # local | openai
    local_base_url: str = "http://localhost:1234/v1"
    local_api_key: str = "lm-studio"
    local_model: str = "local-model"
    local_embedding_model: str = "text-embedding-nomic-embed-text-v1.5"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_provider: str = "local"  # local | openai | hash

    data_dir: Path = ROOT / "data"
    repo_roots: str = "sample_data"
    default_email_to: str = "me@example.com"

    rag_top_k: int = 5
    rag_min_score: float = 0.2
    chunk_words: int = 180
    chunk_overlap_words: int = 30

    use_mcp: bool = False
    allow_unsafe_local_tests: bool = False
    sandbox_image: str = "nexus-sandbox"
    max_search_results: int = 5
    max_sources: int = 5

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "nexus.db"

    @property
    def chroma_dir(self) -> Path:
        return Path(self.data_dir) / "chroma"

    @property
    def upload_dir(self) -> Path:
        return Path(self.data_dir) / "uploads"

    @property
    def outbox_dir(self) -> Path:
        return Path(self.data_dir) / "outbox"

    @property
    def allowed_repo_roots(self) -> list[Path]:
        roots = []
        for part in self.repo_roots.split(","):
            part = part.strip()
            if part:
                p = Path(part)
                roots.append((p if p.is_absolute() else ROOT / p).resolve())
        return roots


settings = Settings()
