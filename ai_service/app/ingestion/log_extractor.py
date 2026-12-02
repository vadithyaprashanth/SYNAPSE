from __future__ import annotations

import csv
import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.config import settings
from app.ingestion.doc_extractor import _extract_entities

TS_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\b")


def _classify_log_line(filename: str, line_num: int, line: str) -> Tuple[bool, str, str, Dict[str, Any]]:
    """
    Return (is_high_signal, timestamp_utc, severity, parsed_dict).
    """
    ts_match = TS_RE.search(line)
    ts = ts_match.group(1) if ts_match else ""
    upper = line.upper()

    if filename == "cloud_acl_audit.json":
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return True, ts, "WARN", {}
        ts = obj.get("timestamp_utc", ts)
        status = str(obj.get("status", "")).upper()
        action = str(obj.get("action", "")).upper()
        details = str(obj.get("details", "")).upper()
        is_sig = (
            status != "SUCCESS"
            or action in {"PUT_BUCKET_ACL", "DELETE_BUCKET", "PUT_BUCKET_POLICY"}
            or "PUBLIC" in details
            or "EXPOS" in details
            or "UNAUTHORIZ" in details
            or "185.220." in str(obj.get("actor_ip", ""))
        )
        sev = "CRITICAL" if ("PUBLIC" in details or action == "PUT_BUCKET_ACL") else ("WARN" if status != "SUCCESS" else "INFO")
        return is_sig, ts, sev, obj

    if filename == "payment_gateway.csv":
        if line_num == 1:
            return False, "", "HEADER", {}
        parts = next(csv.reader([line]), [])
        if len(parts) >= 7:
            ts = parts[0]
            evt, amt_s, status, err = parts[3], parts[4], parts[5], parts[6]
            try:
                amt = float(amt_s)
            except ValueError:
                amt = 0.0
            is_sig = status != "SUCCESS" or bool(err) or evt in {"REFUND_FAILED", "CHARGEBACK_REVERSAL", "REFUND_INIT"} or amt >= 10000
            sev = "ERROR" if status != "SUCCESS" else ("WARN" if evt == "REFUND_INIT" else "INFO")
            return is_sig, ts, sev, {
                "txn_id": parts[1],
                "gateway_ref": parts[2],
                "event_type": evt,
                "amount_inr": amt,
                "status": status,
                "error_code": err,
            }
        return False, ts, "INFO", {}

    if filename == "gifting_events.csv":
        if line_num == 1:
            return False, "", "HEADER", {}
        parts = next(csv.reader([line]), [])
        if len(parts) >= 7:
            ts = parts[0]
            ip = parts[3]
            item = parts[5]
            try:
                amt = float(parts[6])
            except ValueError:
                amt = 0.0
            is_sig = ip.startswith("185.220.") or "185." in ip or amt >= 5000 or (ts >= "2026-11-15" and item == "SUPER_CROWN")
            sev = "WARN" if ip.startswith("185.220.") else "INFO"
            return is_sig, ts, sev, {
                "viewer_id": parts[1],
                "viewer_created_at": parts[2],
                "viewer_ip": ip,
                "creator_id": parts[4],
                "item_type": item,
                "amount_inr": amt,
            }
        return False, ts, "INFO", {}

    # Text logs: auth_access.log, moderation_audit.log, rtmp_ingest.log
    if filename == "auth_access.log":
        is_sig = any(k in upper for k in ("FAILED", "DENIED", "INVALID", "LOCKED", "BRUTE", "ANOMAL", "CRITICAL", "ERROR", "185.220.", "UNAUTHORIZED", "ROOT"))
        sev = "ERROR" if any(k in upper for k in ("FAILED", "DENIED", "CRITICAL", "ERROR")) else "INFO"
        return is_sig, ts, sev, {}

    if filename == "moderation_audit.log":
        is_sig = any(k in upper for k in ("BAN", "SUSPEND", "STRIKE", "THROTTLE", "DISCOVERY_THROTTLE", "ESCALAT", "CRITICAL", "ERROR", "WARN", "QUARANTIN", "HARASS", "FRAUD", "DMCA"))
        sev = "ERROR" if any(k in upper for k in ("BAN", "CRITICAL", "ERROR")) else ("WARN" if "WARN" in upper or "QUARANTIN" in upper or "THROTTLE" in upper else "INFO")
        return is_sig, ts, sev, {}

    if filename == "rtmp_ingest.log":
        is_sig = any(k in upper for k in ("ERROR", "CRITICAL", "OOM", "OUTAGE", "KILL", "FAIL", "CRASH", "REJECT", "TIMEOUT", "DISCONNECT", "INGEST-BOM-03"))
        sev = "CRITICAL" if any(k in upper for k in ("CRITICAL", "OOM", "OUTAGE", "KILL")) else ("ERROR" if "ERROR" in upper or "FAIL" in upper else ("WARN" if "WARN" in upper else "INFO"))
        return is_sig, ts, sev, {}

    return False, ts, "INFO", {}


def ingest_logs(logs_dir: Path | None = None, index_dir: Path | None = None) -> Tuple[List[Dict[str, Any]], int]:
    """
    Ingests all log files into:
      1. Full SQLite FTS5 line index at <index_dir>/logs_index.db (all ~48k lines)
      2. High-signal semantic/BM25 chunks for vector retrieval
    Returns (high_signal_chunks, total_lines_indexed).
    """
    target_dir = logs_dir or settings.LOGS_DIR
    out_dir = index_dir or settings.INDEX_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "logs_index.db"

    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL;")
    cur.execute("PRAGMA synchronous=OFF;")
    cur.execute(
        """
        CREATE TABLE log_lines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT UNIQUE NOT NULL,
            filename TEXT NOT NULL,
            line_number INTEGER NOT NULL,
            timestamp_utc TEXT,
            severity TEXT,
            entities TEXT,
            raw_line TEXT NOT NULL,
            parsed_json TEXT
        );
        """
    )
    cur.execute("CREATE INDEX idx_log_file_line ON log_lines(filename, line_number);")
    cur.execute("CREATE INDEX idx_log_sev ON log_lines(severity);")
    cur.execute("CREATE INDEX idx_log_ts ON log_lines(timestamp_utc);")
    cur.execute(
        """
        CREATE VIRTUAL TABLE log_fts USING fts5(
            source_id UNINDEXED,
            filename,
            line_number UNINDEXED,
            timestamp_utc,
            severity,
            entities,
            raw_line
        );
        """
    )

    high_signal_chunks: List[Dict[str, Any]] = []
    total_lines = 0
    batch_rows: List[Tuple[Any, ...]] = []
    batch_fts: List[Tuple[Any, ...]] = []

    if not target_dir.exists():
        conn.close()
        return [], 0

    for path in sorted(target_dir.iterdir()):
        if not path.is_file():
            continue
        fname = path.name
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line_num, raw in enumerate(f, start=1):
                line = raw.rstrip("\r\n")
                if not line.strip():
                    continue
                total_lines += 1
                is_sig, ts, sev, parsed = _classify_log_line(fname, line_num, line)
                entities = _extract_entities(line)
                ent_str = " ".join(entities)
                source_id = f"log:{fname}:{line_num}"
                parsed_json = json.dumps(parsed) if parsed else ""

                batch_rows.append((source_id, fname, line_num, ts, sev, ent_str, line, parsed_json))
                batch_fts.append((source_id, fname, line_num, ts, sev, ent_str, line))

                if len(batch_rows) >= 2000:
                    cur.executemany(
                        "INSERT INTO log_lines(source_id, filename, line_number, timestamp_utc, severity, entities, raw_line, parsed_json) VALUES (?,?,?,?,?,?,?,?)",
                        batch_rows,
                    )
                    cur.executemany(
                        "INSERT INTO log_fts(source_id, filename, line_number, timestamp_utc, severity, entities, raw_line) VALUES (?,?,?,?,?,?,?)",
                        batch_fts,
                    )
                    batch_rows.clear()
                    batch_fts.clear()

                if is_sig:
                    # Cap ultra-common INFO/WARN lines in vector index while keeping all CRITICAL/ERROR/DENIED/FAILED
                    if fname == "rtmp_ingest.log" and sev == "INFO" and "INGEST-BOM-03" not in line.upper():
                        continue
                    citation = f"[LOG: {fname}:{line_num}]"
                    readable = f"Log Entry {fname}:{line_num} ({ts}) [{sev}]: {line}"
                    high_signal_chunks.append(
                        {
                            "source_id": source_id,
                            "citation": citation,
                            "source_type": "log",
                            "title": f"{fname}:{line_num} [{sev}]",
                            "filename": fname,
                            "record_id": f"{fname}:{line_num}",
                            "page_number": None,
                            "line_number": line_num,
                            "timestamp_utc": ts or None,
                            "content": line,
                            "search_text": readable,
                            "metadata": {
                                "severity": sev,
                                "entities": entities,
                                "parsed": parsed,
                            },
                        }
                    )

    if batch_rows:
        cur.executemany(
            "INSERT INTO log_lines(source_id, filename, line_number, timestamp_utc, severity, entities, raw_line, parsed_json) VALUES (?,?,?,?,?,?,?,?)",
            batch_rows,
        )
        cur.executemany(
            "INSERT INTO log_fts(source_id, filename, line_number, timestamp_utc, severity, entities, raw_line) VALUES (?,?,?,?,?,?,?)",
            batch_fts,
        )

    conn.commit()
    conn.close()
    return high_signal_chunks, total_lines
