from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


SourceType = Literal["document", "sql", "log", "email", "slack"]


class Citation(BaseModel):
    citation: str = Field(..., description="Exact formatted citation, e.g. [DOC: file.pdf#p2]")
    source_type: SourceType
    source_id: str
    filename: Optional[str] = None
    record_id: Optional[str] = None
    page_number: Optional[int] = None
    line_number: Optional[int] = None
    timestamp_utc: Optional[str] = None


class SourceEvidence(BaseModel):
    source_id: str
    citation: str
    source_type: SourceType
    title: str
    filename: Optional[str] = None
    record_id: Optional[str] = None
    page_number: Optional[int] = None
    line_number: Optional[int] = None
    timestamp_utc: Optional[str] = None
    content: str
    relevance_score: Optional[float] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class QueryFilters(BaseModel):
    source_types: Optional[List[SourceType]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    history: List[HistoryMessage] = Field(default_factory=list)
    top_k: int = Field(default=12, ge=1, le=30)
    filters: Optional[QueryFilters] = None
    include_sql: bool = True
    use_reranker: bool = True


class QueryResponse(BaseModel):
    answer: str
    citations: List[Citation] = Field(default_factory=list)
    sources: List[SourceEvidence] = Field(default_factory=list)
    retrieval_metadata: Dict[str, Any] = Field(default_factory=dict)
    conversation_id: Optional[str] = None


class IngestRequest(BaseModel):
    force_rebuild: bool = False


class IngestResponse(BaseModel):
    status: str
    total_chunks: int
    total_log_lines: int
    counts_by_type: Dict[str, int]
    duration_seconds: float
    index_dir: str


class HealthResponse(BaseModel):
    status: str
    service: str
    index_ready: bool
    total_chunks: int
    total_log_lines: int
    gemini_configured: bool
    gemini_model: str
    embedding_model: str
    reranker_model: str
    database_connected: bool
