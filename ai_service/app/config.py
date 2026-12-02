from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

AI_SERVICE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = AI_SERVICE_DIR.parent

# Load root .env first, then local ai_service/.env if present
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(AI_SERVICE_DIR / ".env", override=True)


def _resolve_path(raw: str | None, default: Path) -> Path:
    if not raw:
        return default
    p = Path(raw)
    if not p.is_absolute():
        return (AI_SERVICE_DIR / p).resolve()
    return p.resolve()


class Settings:
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SEC: float = float(os.getenv("GEMINI_TIMEOUT_SEC", "45"))
    GEMINI_MAX_RETRIES: int = int(os.getenv("GEMINI_MAX_RETRIES", "3"))

    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
    RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")

    DATASET_ROOT: Path = _resolve_path(os.getenv("DATASET_ROOT"), PROJECT_ROOT)
    INDEX_DIR: Path = _resolve_path(os.getenv("INDEX_DIR"), AI_SERVICE_DIR / "data_index")

    DB_PATH: Path = DATASET_ROOT / "database" / "mwi_enterprise.db"
    DOCS_DIR: Path = DATASET_ROOT / "documents"
    EMAILS_DIR: Path = DATASET_ROOT / "emails"
    LOGS_DIR: Path = DATASET_ROOT / "logs"
    SLACK_DIR: Path = DATASET_ROOT / "slack"

    AI_SERVICE_HOST: str = os.getenv("AI_SERVICE_HOST", "127.0.0.1")
    AI_SERVICE_PORT: int = int(os.getenv("AI_SERVICE_PORT", "8000"))

    CHUNK_SIZE_CHARS: int = int(os.getenv("CHUNK_SIZE_CHARS", "1200"))
    CHUNK_OVERLAP_CHARS: int = int(os.getenv("CHUNK_OVERLAP_CHARS", "200"))
    DEFAULT_TOP_K: int = int(os.getenv("DEFAULT_TOP_K", "12"))


settings = Settings()
settings.INDEX_DIR.mkdir(parents=True, exist_ok=True)
