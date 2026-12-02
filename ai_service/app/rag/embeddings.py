from __future__ import annotations

import re
import threading
from typing import TYPE_CHECKING, List

from app.config import settings

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder, SentenceTransformer

_lock = threading.Lock()
_embed_model: "SentenceTransformer | None" = None
_rerank_model: "CrossEncoder | None" = None


def get_embedding_model() -> "SentenceTransformer":
    global _embed_model
    if _embed_model is None:
        with _lock:
            if _embed_model is None:
                from sentence_transformers import SentenceTransformer

                try:
                    _embed_model = SentenceTransformer(
                        settings.EMBEDDING_MODEL, device="cpu", local_files_only=True
                    )
                except Exception:
                    _embed_model = SentenceTransformer(settings.EMBEDDING_MODEL, device="cpu")
    return _embed_model


def get_reranker_model() -> "CrossEncoder":
    global _rerank_model
    if _rerank_model is None:
        with _lock:
            if _rerank_model is None:
                from sentence_transformers import CrossEncoder

                try:
                    _rerank_model = CrossEncoder(
                        settings.RERANKER_MODEL, device="cpu", local_files_only=True
                    )
                except Exception:
                    _rerank_model = CrossEncoder(settings.RERANKER_MODEL, device="cpu")
    return _rerank_model


def tokenize_for_bm25(text: str) -> List[str]:
    """
    Tokenize text while preserving structured enterprise identifiers
    (e.g. EMP-001, CR-512, INC-2026-019, PG_ERR_2014, s3://bucket).
    """
    lower = text.lower()
    compound_tokens = re.findall(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*", lower)
    sub_tokens = re.findall(r"[a-z0-9]+", lower)
    combined = compound_tokens + [t for t in sub_tokens if len(t) > 1]
    return combined
