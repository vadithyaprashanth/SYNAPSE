from __future__ import annotations

import json
import pickle
import sqlite3
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from app.config import settings
from app.ingestion.doc_extractor import ingest_documents
from app.ingestion.email_extractor import ingest_emails
from app.ingestion.log_extractor import ingest_logs
from app.ingestion.slack_extractor import ingest_slack
from app.ingestion.sql_indexer import ingest_sqlite_entities, inspect_schema
from app.rag.embeddings import get_embedding_model, tokenize_for_bm25


def run_ingestion(force_rebuild: bool = True) -> Dict[str, Any]:
    start = time.time()
    index_dir = settings.INDEX_DIR
    index_dir.mkdir(parents=True, exist_ok=True)

    faiss_path = index_dir / "faiss.index"
    chunks_db_path = index_dir / "chunks.db"
    bm25_path = index_dir / "bm25.pkl"
    meta_path = index_dir / "index_meta.json"

    if not force_rebuild and faiss_path.exists() and chunks_db_path.exists() and bm25_path.exists() and meta_path.exists():
        with meta_path.open("r", encoding="utf-8") as f:
            meta = json.load(f)
        meta["status"] = "already_indexed"
        meta["duration_seconds"] = round(time.time() - start, 2)
        return meta

    doc_chunks = ingest_documents()
    email_chunks = ingest_emails()
    slack_chunks = ingest_slack()
    log_chunks, total_log_lines = ingest_logs()
    sql_chunks = ingest_sqlite_entities()

    all_chunks = doc_chunks + email_chunks + slack_chunks + log_chunks + sql_chunks

    # Compute dense embeddings using local SentenceTransformer
    model = get_embedding_model()
    texts = [c["search_text"] for c in all_chunks]
    embeddings = model.encode(
        texts,
        batch_size=64,
        show_progress_bar=False,
        normalize_embeddings=True,
        convert_to_numpy=True,
    ).astype(np.float32)

    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, str(faiss_path))

    # Build BM25 index
    tokenized_corpus = [tokenize_for_bm25(t) for t in texts]
    bm25 = BM25Okapi(tokenized_corpus)
    with bm25_path.open("wb") as f:
        pickle.dump(bm25, f)

    # Persist chunk metadata and full text in SQLite for O(1) source_id & vector_idx lookups
    if chunks_db_path.exists():
        chunks_db_path.unlink()
    conn = sqlite3.connect(str(chunks_db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE chunks (
            vec_idx INTEGER PRIMARY KEY,
            source_id TEXT UNIQUE NOT NULL,
            citation TEXT NOT NULL,
            source_type TEXT NOT NULL,
            title TEXT NOT NULL,
            filename TEXT,
            record_id TEXT,
            page_number INTEGER,
            line_number INTEGER,
            timestamp_utc TEXT,
            content TEXT NOT NULL,
            search_text TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        );
        """
    )
    cur.execute("CREATE INDEX idx_chunks_source_type ON chunks(source_type);")
    cur.execute("CREATE INDEX idx_chunks_filename ON chunks(filename);")
    cur.execute("CREATE INDEX idx_chunks_record_id ON chunks(record_id);")

    rows = []
    for idx, c in enumerate(all_chunks):
        rows.append(
            (
                idx,
                c["source_id"],
                c["citation"],
                c["source_type"],
                c["title"],
                c.get("filename"),
                c.get("record_id"),
                c.get("page_number"),
                c.get("line_number"),
                c.get("timestamp_utc"),
                c["content"],
                c["search_text"],
                json.dumps(c.get("metadata", {})),
            )
        )
    cur.executemany(
        """
        INSERT INTO chunks(
            vec_idx, source_id, citation, source_type, title, filename,
            record_id, page_number, line_number, timestamp_utc, content, search_text, metadata_json
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        rows,
    )
    conn.commit()
    conn.close()

    counts = dict(Counter(c["source_type"] for c in all_chunks))
    schema = inspect_schema()
    overview = {
        "status": "indexed",
        "total_chunks": len(all_chunks),
        "total_log_lines": total_log_lines,
        "counts_by_type": counts,
        "embedding_dim": dim,
        "embedding_model": settings.EMBEDDING_MODEL,
        "reranker_model": settings.RERANKER_MODEL,
        "sqlite_tables": {k: v["row_count"] for k, v in schema.items()},
        "document_files": sorted([p.name for p in settings.DOCS_DIR.iterdir() if p.is_file()]) if settings.DOCS_DIR.exists() else [],
        "log_files": sorted([p.name for p in settings.LOGS_DIR.iterdir() if p.is_file()]) if settings.LOGS_DIR.exists() else [],
        "duration_seconds": round(time.time() - start, 2),
        "index_dir": str(index_dir),
    }
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(overview, f, indent=2)
    return overview
