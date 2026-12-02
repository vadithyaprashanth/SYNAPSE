from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Dict, List

from app.rag.vector_store import vector_store


def _logs_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(
        f"file:{vector_store.logs_db_path.resolve().as_posix()}?mode=ro",
        uri=True,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    return conn


def _row_to_log_evidence(row: sqlite3.Row, relevance: float = 0.9) -> Dict[str, Any]:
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
        "relevance_score": relevance,
        "metadata": {
            "severity": row["severity"],
            "parsed": json.loads(row["parsed_json"]) if row["parsed_json"] else {},
        },
    }


def search_logs_fts(query: str, entities: Dict[str, List[str]], limit: int = 20) -> List[Dict[str, Any]]:
    if not vector_store.logs_db_path.exists():
        return []

    conn = _logs_conn()
    results: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    try:
        # 1. Exact entity ID search across all 48,001 lines
        flat_entities: List[str] = []
        for k, vals in entities.items():
            flat_entities.extend(vals)

        for ent in flat_entities[:8]:
            # Escape double quotes for FTS5 phrase match
            safe_ent = ent.replace('"', "")
            rows = conn.execute(
                """
                SELECT l.* FROM log_fts f
                JOIN log_lines l ON f.source_id = l.source_id
                WHERE log_fts MATCH ?
                ORDER BY CASE l.severity WHEN 'CRITICAL' THEN 0 WHEN 'ERROR' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END, l.line_number ASC
                LIMIT ?
                """,
                (f'"{safe_ent}"', 12),
            ).fetchall()
            for r in rows:
                if r["source_id"] not in seen_ids:
                    seen_ids.add(r["source_id"])
                    results.append(_row_to_log_evidence(r, 0.96))

        # 2. Targeted forensic log filters based on query keywords
        q = query.lower()
        forensic_queries: List[Tuple[str, tuple, float]] = []

        if any(k in q for k in ("critical", "security", "breach", "public", "acl", "bucket", "exposure", "pii", "staging")):
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'cloud_acl_audit.json' AND (severity = 'CRITICAL' OR raw_line LIKE '%PUT_BUCKET_ACL%' OR raw_line LIKE '%PUBLIC%') ORDER BY line_number ASC LIMIT 15",
                (),
                0.98,
            ))
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'cloud_acl_audit.json' AND severity = 'WARN' ORDER BY timestamp_utc DESC LIMIT 10",
                (),
                0.88,
            ))

        if any(k in q for k in ("suspicious", "payment", "refund", "chargeback", "gateway", "fraud", "pg_err")):
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'payment_gateway.csv' AND (severity = 'ERROR' OR raw_line LIKE '%CHARGEBACK_REVERSAL%' OR raw_line LIKE '%REFUND_FAILED%') ORDER BY line_number ASC LIMIT 20",
                (),
                0.96,
            ))
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'gifting_events.csv' AND (raw_line LIKE '%185.220.%' OR severity = 'WARN') ORDER BY line_number ASC LIMIT 15",
                (),
                0.94,
            ))

        if any(k in q for k in ("auth", "login", "ssh", "vpn", "sso", "mfa", "brute", "unauthorized", "security")):
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'auth_access.log' AND severity = 'ERROR' ORDER BY timestamp_utc DESC LIMIT 15",
                (),
                0.90,
            ))

        if any(k in q for k in ("rtmp", "ingest", "oom", "outage", "stream", "bom-03", "cdn")):
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'rtmp_ingest.log' AND severity IN ('CRITICAL', 'ERROR') ORDER BY line_number ASC LIMIT 20",
                (),
                0.94,
            ))

        if any(k in q for k in ("moderation", "ban", "suspend", "quarantine", "throttle", "harass", "spam")):
            forensic_queries.append((
                "SELECT * FROM log_lines WHERE filename = 'moderation_audit.log' AND severity IN ('ERROR', 'WARN') ORDER BY timestamp_utc DESC LIMIT 15",
                (),
                0.91,
            ))

        for sql_q, params, score in forensic_queries:
            for r in conn.execute(sql_q, params).fetchall():
                if r["source_id"] not in seen_ids:
                    seen_ids.add(r["source_id"])
                    results.append(_row_to_log_evidence(r, score))

        # 3. General FTS5 keyword search across logs
        tokens = [t for t in re.findall(r"[a-zA-Z0-9_-]{3,}", query) if t.lower() not in {"the", "and", "for", "with", "what", "which", "find", "all", "about", "from", "are", "was", "did"}]
        if tokens:
            fts_expr = " OR ".join(f'"{t}"' for t in tokens[:6])
            rows = conn.execute(
                """
                SELECT l.* FROM log_fts f
                JOIN log_lines l ON f.source_id = l.source_id
                WHERE log_fts MATCH ?
                ORDER BY CASE l.severity WHEN 'CRITICAL' THEN 0 WHEN 'ERROR' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END
                LIMIT ?
                """,
                (fts_expr, limit),
            ).fetchall()
            for r in rows:
                if r["source_id"] not in seen_ids:
                    seen_ids.add(r["source_id"])
                    results.append(_row_to_log_evidence(r, 0.82))
    finally:
        conn.close()

    return results[:limit]
