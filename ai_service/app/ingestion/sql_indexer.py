from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List

from app.config import settings
from app.ingestion.doc_extractor import _extract_entities


def get_ro_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = (db_path or settings.DB_PATH).resolve()
    conn = sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def inspect_schema(db_path: Path | None = None) -> Dict[str, Any]:
    conn = get_ro_connection(db_path)
    try:
        cur = conn.cursor()
        tables = cur.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        schema_info: Dict[str, Any] = {}
        for tbl in tables:
            name = tbl["name"]
            cols_rows = cur.execute(f'PRAGMA table_info("{name}")').fetchall()
            pk_cols = [c["name"] for c in cols_rows if c["pk"] > 0]
            count = cur.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            schema_info[name] = {
                "create_sql": tbl["sql"],
                "primary_key": pk_cols[0] if pk_cols else cols_rows[0]["name"],
                "columns": [{"name": c["name"], "type": c["type"], "pk": bool(c["pk"])} for c in cols_rows],
                "row_count": count,
            }
        return schema_info
    finally:
        conn.close()


def ingest_sqlite_entities(db_path: Path | None = None) -> List[Dict[str, Any]]:
    """
    Indexes high-value SQLite records into chunks with exact [SQL: table:pk] citations
    so hybrid retrieval discovers structured facts alongside unstructured docs/logs.
    """
    conn = get_ro_connection(db_path)
    chunks: List[Dict[str, Any]] = []
    try:
        schema = inspect_schema(db_path)
        cur = conn.cursor()
        for table, info in schema.items():
            pk_col = info["primary_key"]
            if table == "transactions":
                # Index non-completed/suspicious transactions for semantic discovery; full 2500 rows queried via SQL agent
                rows = cur.execute(
                    'SELECT * FROM "transactions" WHERE status != \'COMPLETED\' OR amount_inr >= 5000'
                ).fetchall()
            else:
                rows = cur.execute(f'SELECT * FROM "{table}"').fetchall()

            for row in rows:
                d = dict(row)
                pk_val = str(d[pk_col])
                kv_text = " | ".join(f"{k}={v}" for k, v in d.items() if v is not None)
                ts = d.get("created_at") or d.get("detected_at") or d.get("issued_at") or d.get("paid_at") or d.get("updated_at") or d.get("granted_at")
                citation = f"[SQL: {table}:{pk_val}]"
                source_id = f"sql:{table}:{pk_val}"
                chunks.append(
                    {
                        "source_id": source_id,
                        "citation": citation,
                        "source_type": "sql",
                        "title": f"{table}:{pk_val}",
                        "filename": table,
                        "record_id": pk_val,
                        "page_number": None,
                        "line_number": None,
                        "timestamp_utc": str(ts) if ts else None,
                        "content": kv_text,
                        "search_text": f"SQLite Table {table} Record {pk_val}: {kv_text}",
                        "metadata": {
                            "table": table,
                            "primary_key": pk_col,
                            "row": d,
                            "entities": _extract_entities(kv_text),
                        },
                    }
                )
    finally:
        conn.close()
    return chunks
