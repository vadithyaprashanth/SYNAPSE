from __future__ import annotations

import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

import sqlparse

from app.ingestion.sql_indexer import get_ro_connection, inspect_schema

FORBIDDEN_SQL_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "REPLACE",
    "TRUNCATE", "ATTACH", "DETACH", "PRAGMA", "VACUUM", "REINDEX",
    "LOAD_EXTENSION", "GRANT", "REVOKE", "COMMIT", "ROLLBACK", "SAVEPOINT",
}


class UnsafeSQLError(ValueError):
    pass


def validate_safe_select_sql(raw_sql: str) -> str:
    """Strictly validate that SQL is a single read-only SELECT / WITH-SELECT query."""
    cleaned = raw_sql.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    cleaned = cleaned.rstrip(";").strip()
    if not cleaned:
        raise UnsafeSQLError("Empty SQL query.")

    statements = [s for s in sqlparse.parse(cleaned) if str(s).strip()]
    if len(statements) != 1:
        raise UnsafeSQLError("Only a single SQL statement is permitted.")

    stmt = statements[0]
    if stmt.get_type() != "SELECT":
        raise UnsafeSQLError(f"Only SELECT statements are permitted (got {stmt.get_type()}).")

    # Check tokens outside string literals for forbidden keywords or stacked semicolons
    for tok in stmt.flatten():
        if tok.ttype in (sqlparse.tokens.String.Single, sqlparse.tokens.String.Symbol):
            continue
        val_upper = tok.value.strip().upper()
        if ";" in val_upper:
            raise UnsafeSQLError("Stacked SQL statements are forbidden.")
        if val_upper in FORBIDDEN_SQL_KEYWORDS:
            raise UnsafeSQLError(f"Forbidden SQL keyword detected: {val_upper}")

    if not re.search(r"\bLIMIT\s+\d+\b", cleaned, flags=re.IGNORECASE):
        cleaned = f"{cleaned} LIMIT 100"
    return cleaned


def _format_sql_evidence(
    table: str,
    pk_col: str,
    rows: List[Dict[str, Any]],
    query_note: str,
    relevance: float = 0.92,
) -> List[Dict[str, Any]]:
    evidences: List[Dict[str, Any]] = []
    for r in rows:
        pk_val = r.get(pk_col)
        if pk_val is not None:
            pk_str = str(pk_val)
            citation = f"[SQL: {table}:{pk_str}]"
            source_id = f"sql:{table}:{pk_str}"
        else:
            # Aggregate result without PK column — do not fabricate a PK citation
            citation = f"[SQL: {table}:aggregate]"
            source_id = f"sql:{table}:aggregate"
        content = " | ".join(f"{k}={v}" for k, v in r.items() if v is not None)
        evidences.append(
            {
                "source_id": source_id,
                "citation": citation,
                "source_type": "sql",
                "title": f"SQL {table} ({pk_val})" if pk_val is not None else f"SQL {table} Summary",
                "filename": table,
                "record_id": str(pk_val) if pk_val is not None else "aggregate",
                "page_number": None,
                "line_number": None,
                "timestamp_utc": r.get("created_at") or r.get("detected_at") or r.get("paid_at") or r.get("issued_at"),
                "content": f"[{query_note}] {content}",
                "relevance_score": relevance,
                "metadata": {"table": table, "row": r, "query_note": query_note},
            }
        )
    return evidences


def lookup_exact_sql_entities(entities: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    """Deterministic exact-ID lookups across all SQLite tables."""
    conn = get_ro_connection()
    results: List[Dict[str, Any]] = []
    try:
        cur = conn.cursor()
        for emp_id in entities.get("employee", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM employees WHERE emp_id = ?", (emp_id,)).fetchall()]
            results.extend(_format_sql_evidence("employees", "emp_id", rows, f"Employee {emp_id}", 0.99))
            perms = [dict(r) for r in cur.execute("SELECT * FROM role_permissions WHERE emp_id = ?", (emp_id,)).fetchall()]
            results.extend(_format_sql_evidence("role_permissions", "perm_id", perms, f"Permissions for {emp_id}", 0.94))
            incs = [dict(r) for r in cur.execute("SELECT * FROM incidents WHERE owner_id = ?", (emp_id,)).fetchall()]
            results.extend(_format_sql_evidence("incidents", "incident_id", incs, f"Incidents owned by {emp_id}", 0.94))
            prjs = [dict(r) for r in cur.execute("SELECT * FROM projects WHERE lead_emp_id = ?", (emp_id,)).fetchall()]
            results.extend(_format_sql_evidence("projects", "project_id", prjs, f"Projects led by {emp_id}", 0.92))

        for cr_id in entities.get("creator", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM creators WHERE creator_id = ?", (cr_id,)).fetchall()]
            results.extend(_format_sql_evidence("creators", "creator_id", rows, f"Creator {cr_id}", 0.99))
            ch = [dict(r) for r in cur.execute("SELECT * FROM channel_status WHERE creator_id = ?", (cr_id,)).fetchall()]
            results.extend(_format_sql_evidence("channel_status", "creator_id", ch, f"Channel status {cr_id}", 0.96))
            pays = [dict(r) for r in cur.execute("SELECT * FROM payouts WHERE creator_id = ?", (cr_id,)).fetchall()]
            results.extend(_format_sql_evidence("payouts", "payout_id", pays, f"Payouts for {cr_id}", 0.96))
            dmca = [dict(r) for r in cur.execute("SELECT * FROM dmca_strikes WHERE creator_id = ?", (cr_id,)).fetchall()]
            results.extend(_format_sql_evidence("dmca_strikes", "strike_id", dmca, f"DMCA strikes for {cr_id}", 0.96))
            ovrs = [dict(r) for r in cur.execute("SELECT * FROM fraud_overrides WHERE creator_id = ?", (cr_id,)).fetchall()]
            results.extend(_format_sql_evidence("fraud_overrides", "override_id", ovrs, f"Fraud overrides for {cr_id}", 0.95))

        for txn_id in entities.get("transaction", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM transactions WHERE txn_id = ?", (txn_id,)).fetchall()]
            results.extend(_format_sql_evidence("transactions", "txn_id", rows, f"Transaction {txn_id}", 0.99))

        for pay_id in entities.get("payout", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM payouts WHERE payout_id = ?", (pay_id,)).fetchall()]
            results.extend(_format_sql_evidence("payouts", "payout_id", rows, f"Payout {pay_id}", 0.99))

        for inc_id in entities.get("incident", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM incidents WHERE incident_id = ?", (inc_id,)).fetchall()]
            results.extend(_format_sql_evidence("incidents", "incident_id", rows, f"Incident {inc_id}", 0.99))

        for str_id in entities.get("strike", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM dmca_strikes WHERE strike_id = ?", (str_id,)).fetchall()]
            results.extend(_format_sql_evidence("dmca_strikes", "strike_id", rows, f"Strike {str_id}", 0.99))

        for ovr_id in entities.get("override", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM fraud_overrides WHERE override_id = ?", (ovr_id,)).fetchall()]
            results.extend(_format_sql_evidence("fraud_overrides", "override_id", rows, f"Override {ovr_id}", 0.99))

        for prj_id in entities.get("project", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM projects WHERE project_id = ?", (prj_id,)).fetchall()]
            results.extend(_format_sql_evidence("projects", "project_id", rows, f"Project {prj_id}", 0.99))

        for ag_id in entities.get("agency", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM agencies WHERE agency_id = ?", (ag_id,)).fetchall()]
            results.extend(_format_sql_evidence("agencies", "agency_id", rows, f"Agency {ag_id}", 0.99))
            crs = [dict(r) for r in cur.execute("SELECT * FROM creators WHERE agency_id = ?", (ag_id,)).fetchall()]
            results.extend(_format_sql_evidence("creators", "creator_id", crs, f"Creators under {ag_id}", 0.95))

        for perm_id in entities.get("permission", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM role_permissions WHERE perm_id = ?", (perm_id,)).fetchall()]
            results.extend(_format_sql_evidence("role_permissions", "perm_id", rows, f"Permission {perm_id}", 0.99))

        for vwr_id in entities.get("viewer", []):
            rows = [dict(r) for r in cur.execute("SELECT * FROM transactions WHERE viewer_id = ? LIMIT 30", (vwr_id,)).fetchall()]
            results.extend(_format_sql_evidence("transactions", "txn_id", rows, f"Transactions by {vwr_id}", 0.96))
    finally:
        conn.close()
    return results


def run_deterministic_sql_patterns(query: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Run targeted, safe SQL queries for common enterprise analytics patterns."""
    q = query.lower()
    conn = get_ro_connection()
    evidences: List[Dict[str, Any]] = []
    executed_queries: List[str] = []
    try:
        cur = conn.cursor()

        if "pending" in q and "payout" in q:
            sql = (
                "SELECT p.payout_id, p.creator_id, c.handle, c.tier, c.kyc_status, "
                "p.gross_inr, p.platform_fee_inr, p.net_inr, p.status, p.approved_by, p.paid_at "
                "FROM payouts p JOIN creators c ON p.creator_id = c.creator_id "
                "WHERE p.status = 'PENDING' ORDER BY p.net_inr DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("payouts", "payout_id", rows, "Pending payouts joined with creators", 0.97))

        if "frozen" in q and "payout" in q:
            sql = (
                "SELECT p.payout_id, p.creator_id, c.handle, c.tier, c.kyc_status, "
                "p.gross_inr, p.platform_fee_inr, p.net_inr, p.status, p.approved_by "
                "FROM payouts p JOIN creators c ON p.creator_id = c.creator_id "
                "WHERE p.status = 'FROZEN' ORDER BY p.net_inr DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("payouts", "payout_id", rows, "Frozen payouts joined with creators", 0.97))

        if any(k in q for k in ("critical", "security incident", "incidents", "sev-1", "sev-2")):
            sql = (
                "SELECT i.incident_id, i.title, i.severity, i.detected_at, i.notified_at, "
                "i.owner_id, e.name AS owner_name, e.department "
                "FROM incidents i LEFT JOIN employees e ON i.owner_id = e.emp_id "
                "ORDER BY i.severity ASC, i.detected_at DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("incidents", "incident_id", rows, "All recorded incidents", 0.97))

        if any(k in q for k in ("suspicious", "fraud", "failed_reversal", "refunded", "chargeback", "anomalous")):
            sql = (
                "SELECT t.txn_id, t.viewer_id, t.creator_id, c.handle, t.item_type, t.amount_inr, t.status, t.created_at "
                "FROM transactions t JOIN creators c ON t.creator_id = c.creator_id "
                "WHERE t.status IN ('FAILED_REVERSAL', 'REFUNDED') ORDER BY t.amount_inr DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("transactions", "txn_id", rows, "Suspicious/failed/refunded transactions", 0.96))

            sql_ovr = (
                "SELECT f.override_id, f.creator_id, c.handle, f.analyst_id, f.reason, f.created_at "
                "FROM fraud_overrides f LEFT JOIN creators c ON f.creator_id = c.creator_id LIMIT 30"
            )
            executed_queries.append(sql_ovr)
            rows_ovr = [dict(r) for r in cur.execute(sql_ovr).fetchall()]
            evidences.extend(_format_sql_evidence("fraud_overrides", "override_id", rows_ovr, "Fraud overrides", 0.92))

        if "dmca" in q or "strike" in q or "copyright" in q:
            sql = (
                "SELECT d.strike_id, d.creator_id, c.handle, d.claimant, d.content_reference, d.issued_at, d.status "
                "FROM dmca_strikes d LEFT JOIN creators c ON d.creator_id = c.creator_id "
                "ORDER BY d.issued_at DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("dmca_strikes", "strike_id", rows, "DMCA strikes", 0.96))

        if "throttle" in q or "channel_status" in q:
            sql = (
                "SELECT cs.creator_id, c.handle, cs.is_live, cs.strike_count, cs.discovery_throttle_flag, cs.updated_by, cs.updated_at "
                "FROM channel_status cs JOIN creators c ON cs.creator_id = c.creator_id "
                "WHERE cs.discovery_throttle_flag = 1 OR cs.strike_count > 0 LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("channel_status", "creator_id", rows, "Throttled/striked channels", 0.95))

        if "novatalent" in q or "ag-09" in q:
            sql = (
                "SELECT p.payout_id, p.creator_id, c.handle, c.agency_id, p.gross_inr, p.platform_fee_inr, p.net_inr, p.status, p.paid_at "
                "FROM payouts p JOIN creators c ON p.creator_id = c.creator_id "
                "WHERE c.agency_id = 'AG-09' ORDER BY p.paid_at DESC LIMIT 50"
            )
            executed_queries.append(sql)
            rows = [dict(r) for r in cur.execute(sql).fetchall()]
            evidences.extend(_format_sql_evidence("payouts", "payout_id", rows, "NovaTalent AG-09 payouts", 0.98))

    finally:
        conn.close()
    return evidences, executed_queries


def execute_generated_sql(
    sql: str,
    table_hint: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Validate and execute a Gemini-generated SELECT query on the read-only SQLite DB."""
    safe_sql = validate_safe_select_sql(sql)
    schema = inspect_schema()
    conn = get_ro_connection()
    try:
        rows = [dict(r) for r in conn.execute(safe_sql).fetchall()]
    finally:
        conn.close()

    if not rows:
        return [], safe_sql

    # Infer primary table & pk_col from returned columns and table_hint
    cols = set(rows[0].keys())
    matched_table = table_hint if table_hint in schema else None
    matched_pk = schema[matched_table]["primary_key"] if matched_table else None

    if not matched_table or matched_pk not in cols:
        for tname, tinfo in schema.items():
            if tinfo["primary_key"] in cols:
                matched_table = tname
                matched_pk = tinfo["primary_key"]
                break

    if not matched_table:
        matched_table = "database"
        matched_pk = "aggregate"

    evidences = _format_sql_evidence(matched_table, matched_pk, rows, f"SQL Query: {safe_sql}", 0.93)
    return evidences, safe_sql


def get_schema_prompt_text() -> str:
    schema = inspect_schema()
    lines = ["SQLite Database Schema (READ-ONLY):"]
    for name, info in schema.items():
        col_desc = ", ".join(
            f"{c['name']} ({c['type']}{' PK' if c['pk'] else ''})"
            for c in info["columns"]
        )
        lines.append(f"- Table `{name}` ({info['row_count']} rows, PK={info['primary_key']}): {col_desc}")
    return "\n".join(lines)
