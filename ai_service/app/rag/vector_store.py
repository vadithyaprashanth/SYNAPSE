from __future__ import annotations

import json
import pickle
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import faiss

from app.config import settings


class VectorStore:
    def __init__(self, index_dir: Path | None = None) -> None:
        self.index_dir = index_dir or settings.INDEX_DIR
        self._lock = threading.Lock()
        self._faiss_index: Optional[faiss.Index] = None
        self._bm25: Any = None
        self._meta: Optional[Dict[str, Any]] = None

    @property
    def chunks_db_path(self) -> Path:
        return self.index_dir / "chunks.db"

    @property
    def logs_db_path(self) -> Path:
        return self.index_dir / "logs_index.db"

    @property
    def faiss_path(self) -> Path:
        return self.index_dir / "faiss.index"

    @property
    def bm25_path(self) -> Path:
        return self.index_dir / "bm25.pkl"

    @property
    def meta_path(self) -> Path:
        return self.index_dir / "index_meta.json"

    def is_ready(self) -> bool:
        return (
            self.faiss_path.exists()
            and self.bm25_path.exists()
            and self.chunks_db_path.exists()
            and self.meta_path.exists()
        )

    def invalidate(self) -> None:
        with self._lock:
            self._faiss_index = None
            self._bm25 = None
            self._meta = None

    def ensure_loaded(self) -> None:
        if self._faiss_index is not None and self._bm25 is not None:
            return
        with self._lock:
            if self._faiss_index is None and self.faiss_path.exists():
                self._faiss_index = faiss.read_index(str(self.faiss_path))
            if self._bm25 is None and self.bm25_path.exists():
                with self.bm25_path.open("rb") as f:
                    self._bm25 = pickle.load(f)
            if self._meta is None and self.meta_path.exists():
                with self.meta_path.open("r", encoding="utf-8") as f:
                    self._meta = json.load(f)

    def get_meta(self) -> Dict[str, Any]:
        self.ensure_loaded()
        return self._meta or {}

    def _chunks_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            f"file:{self.chunks_db_path.resolve().as_posix()}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        return conn

    def _logs_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            f"file:{self.logs_db_path.resolve().as_posix()}?mode=ro",
            uri=True,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _row_to_chunk(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "vec_idx": row["vec_idx"],
            "source_id": row["source_id"],
            "citation": row["citation"],
            "source_type": row["source_type"],
            "title": row["title"],
            "filename": row["filename"],
            "record_id": row["record_id"],
            "page_number": row["page_number"],
            "line_number": row["line_number"],
            "timestamp_utc": row["timestamp_utc"],
            "content": row["content"],
            "search_text": row["search_text"],
            "metadata": json.loads(row["metadata_json"] or "{}"),
        }

    def get_chunks_by_indices(self, indices: List[int]) -> Dict[int, Dict[str, Any]]:
        if not indices or not self.chunks_db_path.exists():
            return {}
        conn = self._chunks_conn()
        try:
            placeholders = ",".join("?" for _ in indices)
            rows = conn.execute(
                f"SELECT * FROM chunks WHERE vec_idx IN ({placeholders})",
                indices,
            ).fetchall()
            return {r["vec_idx"]: self._row_to_chunk(r) for r in rows}
        finally:
            conn.close()

    def get_source_by_id(self, source_id: str) -> Optional[Dict[str, Any]]:
        # Check chunks.db first
        if self.chunks_db_path.exists():
            conn = self._chunks_conn()
            try:
                row = conn.execute("SELECT * FROM chunks WHERE source_id = ?", (source_id,)).fetchone()
                if row:
                    return self._row_to_chunk(row)
                # Also match by citation or record_id prefix
                row = conn.execute("SELECT * FROM chunks WHERE citation = ? LIMIT 1", (source_id,)).fetchone()
                if row:
                    return self._row_to_chunk(row)
            finally:
                conn.close()

        # Check logs_index.db
        if self.logs_db_path.exists() and source_id.startswith("log:"):
            conn = self._logs_conn()
            try:
                row = conn.execute("SELECT * FROM log_lines WHERE source_id = ?", (source_id,)).fetchone()
                if row:
                    return {
                        "source_id": row["source_id"],
                        "citation": f"[LOG: {row['filename']}:{row['line_number']}]",
                        "source_type": "log",
                        "title": f"{row['filename']}:{row['line_number']} [{row['severity']}]",
                        "filename": row["filename"],
                        "record_id": f"{row['filename']}:{row['line_number']}",
                        "page_number": None,
                        "line_number": row["line_number"],
                        "timestamp_utc": row["timestamp_utc"],
                        "content": row["raw_line"],
                        "metadata": {
                            "severity": row["severity"],
                            "parsed": json.loads(row["parsed_json"]) if row["parsed_json"] else {},
                        },
                    }
            finally:
                conn.close()

        # Check SQLite mwi_enterprise.db dynamically if source_id is sql:<table>:<pk>
        if source_id.startswith("sql:"):
            parts = source_id.split(":", 2)
            if len(parts) == 3:
                _, table, pk_val = parts
                from app.ingestion.sql_indexer import get_ro_connection, inspect_schema

                schema = inspect_schema()
                if table in schema:
                    pk_col = schema[table]["primary_key"]
                    conn = get_ro_connection()
                    try:
                        row = conn.execute(f'SELECT * FROM "{table}" WHERE "{pk_col}" = ?', (pk_val,)).fetchone()
                        if row:
                            d = dict(row)
                            return {
                                "source_id": source_id,
                                "citation": f"[SQL: {table}:{pk_val}]",
                                "source_type": "sql",
                                "title": f"{table}:{pk_val}",
                                "filename": table,
                                "record_id": pk_val,
                                "page_number": None,
                                "line_number": None,
                                "timestamp_utc": d.get("created_at") or d.get("detected_at"),
                                "content": " | ".join(f"{k}={v}" for k, v in d.items() if v is not None),
                                "metadata": {"table": table, "primary_key": pk_col, "row": d},
                            }
                    finally:
                        conn.close()
        return None


vector_store = VectorStore()
