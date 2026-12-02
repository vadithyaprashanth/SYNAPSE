from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.ingestion.pipeline import run_ingestion
from app.ingestion.sql_indexer import inspect_schema
from app.models import HealthResponse, IngestRequest, IngestResponse, QueryRequest, QueryResponse
from app.rag.embeddings import get_embedding_model, get_reranker_model
from app.rag.pipeline import run_rag_query
from app.rag.vector_store import vector_store


def _warmup_models() -> None:
    try:
        get_embedding_model()
        get_reranker_model()
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Auto-load persisted index if present and warm models in background
    if vector_store.is_ready():
        vector_store.ensure_loaded()
    threading.Thread(target=_warmup_models, daemon=True).start()
    yield


app = FastAPI(
    title="MWI Enterprise RAG AI Service",
    version="1.0.0",
    description="Hybrid RAG + Read-Only SQL + Forensic Log AI Service for Media Wave Interactive",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    ready = vector_store.is_ready()
    meta = vector_store.get_meta() if ready else {}
    api_key = os.getenv("GEMINI_API_KEY", "").strip() or settings.GEMINI_API_KEY
    gemini_ok = bool(api_key and api_key != "your_gemini_api_key_here")
    db_ok = settings.DB_PATH.exists()
    return HealthResponse(
        status="ok",
        service="mwi-ai-service",
        index_ready=ready,
        total_chunks=meta.get("total_chunks", 0),
        total_log_lines=meta.get("total_log_lines", 0),
        gemini_configured=gemini_ok,
        gemini_model=os.getenv("GEMINI_MODEL", "").strip() or settings.GEMINI_MODEL,
        embedding_model=settings.EMBEDDING_MODEL,
        reranker_model=settings.RERANKER_MODEL,
        database_connected=db_ok,
    )


@app.post("/rag/ingest", response_model=IngestResponse)
def ingest(req: IngestRequest) -> IngestResponse:
    res = run_ingestion(force_rebuild=req.force_rebuild)
    vector_store.invalidate()
    vector_store.ensure_loaded()
    return IngestResponse(
        status=res["status"],
        total_chunks=res["total_chunks"],
        total_log_lines=res["total_log_lines"],
        counts_by_type=res["counts_by_type"],
        duration_seconds=res["duration_seconds"],
        index_dir=res["index_dir"],
    )


@app.post("/rag/query", response_model=QueryResponse)
def query_rag(req: QueryRequest) -> QueryResponse:
    if not vector_store.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Vector index is not built yet. Run POST /rag/ingest first.",
        )
    return run_rag_query(req)


@app.get("/rag/sources/{source_id:path}")
def get_source(source_id: str):
    item = vector_store.get_source_by_id(source_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Source '{source_id}' not found.")
    return item


@app.get("/rag/dataset/overview")
def dataset_overview():
    meta = vector_store.get_meta()
    schema = inspect_schema()
    return {
        "index_ready": vector_store.is_ready(),
        "index_meta": meta,
        "sqlite_schema": {
            k: {"row_count": v["row_count"], "primary_key": v["primary_key"], "columns": v["columns"]}
            for k, v in schema.items()
        },
    }
