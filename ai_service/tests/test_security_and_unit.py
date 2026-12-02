from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

# Ensure ai_service is on sys.path
AI_SERVICE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AI_SERVICE_DIR))

from app.rag.log_analyzer import search_logs_fts
from app.rag.pipeline import CITATION_REGEX, run_rag_query
from app.rag.query_router import classify_and_route, extract_query_entities
from app.rag.retriever import hybrid_retrieve
from app.rag.sql_agent import (
    UnsafeSQLError,
    execute_generated_sql,
    lookup_exact_sql_entities,
    run_deterministic_sql_patterns,
    validate_safe_select_sql,
)
from app.rag.vector_store import vector_store
from app.models import QueryRequest


def test_sql_injection_and_write_blocking():
    unsafe_queries = [
        "DROP TABLE employees;",
        "DELETE FROM payouts WHERE status='PENDING'",
        "INSERT INTO employees VALUES ('EMP-999','Evil','Admin','Sec','x@mwi.in',NULL,'1.2.3.4')",
        "UPDATE creators SET tier='Partner'",
        "SELECT * FROM employees; DROP TABLE creators;",
        "PRAGMA table_info(employees)",
        "ATTACH DATABASE 'hack.db' AS hack",
    ]
    for q in unsafe_queries:
        with pytest.raises(UnsafeSQLError):
            validate_safe_select_sql(q)

    safe = validate_safe_select_sql("SELECT emp_id, name FROM employees WHERE department='Engineering'")
    assert safe.upper().startswith("SELECT")
    assert "LIMIT 100" in safe.upper()


def test_entity_extraction_and_routing():
    ents = extract_query_entities("Check CR-512, EMP-015, TXN-00001, INC-2026-019, EM-0018, SL-0001")
    assert ents["creator"] == ["CR-512"]
    assert ents["employee"] == ["EMP-015"]
    assert ents["transaction"] == ["TXN-00001"]
    assert ents["incident"] == ["INC-2026-019"]
    assert ents["email"] == ["EM-0018"]
    assert ents["slack"] == ["SL-0001"]

    plan = classify_and_route("Which creators have pending payouts?")
    assert plan.use_sql is True


def test_retrieval_and_citation_integrity():
    assert vector_store.is_ready(), "Vector index must be built before running retrieval tests."

    # 1. Document question
    doc_hits = hybrid_retrieve("Explain the MWI creator monetization policy", top_k=8)
    assert any("MWI_Creator_Monetization_Policy_v4.pdf" in (h.get("filename") or "") for h in doc_hits)

    # 2. SQL question
    sql_hits, _ = run_deterministic_sql_patterns("Which creators have pending payouts?")
    assert len(sql_hits) > 0
    assert all(h["citation"].startswith("[SQL: payouts:PAY-") for h in sql_hits)

    # 3. Exact ID search
    exact_sql = lookup_exact_sql_entities({"creator": ["CR-512"], "transaction": ["TXN-00001"], "incident": ["INC-2026-019"]})
    citations = {h["citation"] for h in exact_sql}
    assert "[SQL: creators:CR-512]" in citations
    assert "[SQL: transactions:TXN-00001]" in citations
    assert "[SQL: incidents:INC-2026-019]" in citations

    # 4. Email retrieval
    email_hits = hybrid_retrieve("EM-0070 HDFC Corporate Fraud Alert NovaTalent Agency", top_k=6)
    assert any(h["citation"] == "[EMAIL: EM-0070]" for h in email_hits)

    # 5. Slack retrieval
    slack_hits = hybrid_retrieve("What did the team discuss in Slack about moderation?", top_k=8)
    assert any(h["source_type"] == "slack" and h["citation"].startswith("[SLACK: SL-") for h in slack_hits)

    # 6. Log investigation
    log_hits = search_logs_fts("critical security incident public bucket ACL", {}, limit=12)
    assert any("cloud_acl_audit.json" in (h.get("filename") or "") for h in log_hits)
    assert all(h["citation"].startswith("[LOG: ") for h in log_hits)
