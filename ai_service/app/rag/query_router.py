from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List


ID_PATTERNS: Dict[str, str] = {
    "employee": r"\bEMP-\d{3}\b",
    "creator": r"\bCR-\d{3}\b",
    "transaction": r"\bTXN-\d{5}\b",
    "payout": r"\bPAY-\d{4}\b",
    "incident": r"\bINC-\d{4}-\d{3}\b",
    "strike": r"\bSTR-\d{3}\b",
    "override": r"\bOVR-\d{3}\b",
    "project": r"\bPRJ-\d{2}\b",
    "agency": r"\bAG-\d{2}\b",
    "permission": r"\bPERM-\d{4}\b",
    "viewer": r"\bVWR-\d{4}\b",
    "email": r"\bEM-\d{4}\b",
    "slack": r"\bSL-\d{4}\b",
    "pg_error": r"\bPG_ERR_\d{4}\b",
    "ip": r"\b\d{1,3}(?:\.\d{1,3}){3}\b",
}


@dataclass
class QueryPlan:
    query: str
    intent: str  # sql_analytics, exact_lookup, log_investigation, policy_document, comms_search, multi_source
    entities: Dict[str, List[str]] = field(default_factory=dict)
    use_sql: bool = False
    use_logs: bool = False
    use_hybrid: bool = True
    preferred_sources: List[str] = field(default_factory=list)


def extract_query_entities(query: str) -> Dict[str, List[str]]:
    found: Dict[str, List[str]] = {}
    for kind, pattern in ID_PATTERNS.items():
        matches = re.findall(pattern, query, flags=re.IGNORECASE)
        if matches:
            # Normalize uppercase for MWI IDs
            normalized = [m.upper() if kind != "ip" else m for m in matches]
            found[kind] = sorted(set(normalized))
    return found


def classify_and_route(query: str, include_sql: bool = True) -> QueryPlan:
    q = query.lower()
    entities = extract_query_entities(query)

    sql_keywords = (
        "how many", "count", "total", "sum", "average", "pending", "frozen", "paid",
        "payout", "payouts", "creator", "creators", "employee", "employees", "agency",
        "agencies", "transaction", "transactions", "kyc", "watch hours", "ad_split",
        "dmca strike", "strikes", "fraud override", "overrides", "incidents", "sev-1",
        "sev-2", "sev-3", "permission", "permissions", "role", "project", "projects",
        "top ", "highest", "lowest", "list all", "which creators", "who is", "who leads",
        "revenue", "gross", "net", "fee", "refunded", "failed_reversal", "throttle",
    )
    log_keywords = (
        "log", "logs", "audit", "acl", "s3", "bucket", "public", "exposed", "pii",
        "auth", "login", "failed", "denied", "ip ", "185.220", "rtmp", "ingest",
        "oom", "outage", "payment gateway", "pg_err", "refund_failed", "chargeback",
        "suspicious", "velocity", "gifting", "moderation", "quarantine", "ban",
        "critical security", "security incident", "breach", "unauthorized",
    )
    comms_keywords = (
        "slack", "channel", "discuss", "discussed", "said", "email", "emails", "sent",
        "thread", "dmca notice", "fraud alert", "hdfc", "attachment", "message",
    )
    doc_keywords = (
        "policy", "monetization", "guideline", "sop", "runbook", "postmortem",
        "architecture", "sla", "handbook", "town hall", "financial", "report",
        "q1", "q2", "q3", "q4", "diwali", "promo", "webrtc", "sdk", "glossary",
        "compare", "summarize", "explain", "cdn incident", "chat incident", "playbook",
    )

    want_sql = include_sql and (
        any(k in q for k in sql_keywords)
        or any(k in entities for k in ("employee", "creator", "transaction", "payout", "incident", "strike", "override", "project", "agency", "permission"))
    )
    want_logs = any(k in q for k in log_keywords) or any(k in entities for k in ("pg_error", "ip", "viewer", "transaction", "creator", "incident"))
    want_comms = any(k in q for k in comms_keywords) or any(k in entities for k in ("email", "slack"))
    want_docs = any(k in q for k in doc_keywords)

    # Determine primary intent
    if entities and not want_sql and not want_logs and len(q.split()) <= 10:
        intent = "exact_lookup"
    elif sum([want_sql, want_logs, want_comms, want_docs]) >= 2 or "incident" in q or "suspicious" in q or "compare" in q or "investigat" in q:
        intent = "multi_source"
    elif want_sql:
        intent = "sql_analytics"
    elif want_logs:
        intent = "log_investigation"
    elif want_comms:
        intent = "comms_search"
    elif want_docs:
        intent = "policy_document"
    else:
        intent = "multi_source"

    preferred: List[str] = []
    if want_docs:
        preferred.append("document")
    if want_sql:
        preferred.append("sql")
    if want_logs:
        preferred.append("log")
    if want_comms:
        preferred.extend(["slack", "email"])

    return QueryPlan(
        query=query,
        intent=intent,
        entities=entities,
        use_sql=want_sql or intent in ("exact_lookup", "multi_source"),
        use_logs=want_logs or intent in ("exact_lookup", "multi_source"),
        use_hybrid=True,
        preferred_sources=preferred,
    )
