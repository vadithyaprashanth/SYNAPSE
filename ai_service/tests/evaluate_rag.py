from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

AI_SERVICE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AI_SERVICE_DIR))

from app.models import QueryRequest
from app.rag.pipeline import CITATION_REGEX, run_rag_query
from app.rag.vector_store import vector_store


EVAL_CASES: List[Dict[str, Any]] = [
    {
        "id": "eval_01_document",
        "category": "Document Question",
        "query": "Explain the MWI creator monetization policy, including tiers and ad revenue splits.",
        "expected_source_types": ["document"],
        "expected_substrings": ["MWI_Creator_Monetization_Policy_v4.pdf"],
        "expected_keywords": ["Partner", "Affiliate", "70", "60"],
    },
    {
        "id": "eval_02_sql",
        "category": "SQL Question",
        "query": "Which creators have pending payouts?",
        "expected_source_types": ["sql"],
        "expected_substrings": ["[SQL: payouts:"],
        "expected_keywords": ["PENDING"],
    },
    {
        "id": "eval_03_exact_id",
        "category": "Exact Identifier Search",
        "query": "What happened with creator CR-512 and DMCA notice EM-0018?",
        "expected_source_types": ["sql", "email"],
        "expected_substrings": ["CR-512", "EM-0018"],
        "expected_keywords": ["VortexPlays", "Apex Audio"],
    },
    {
        "id": "eval_04_email",
        "category": "Email Retrieval",
        "query": "Summarize the HDFC fraud alert email regarding NovaTalent Agency AG-09.",
        "expected_source_types": ["email"],
        "expected_substrings": ["EM-0070"],
        "expected_keywords": ["PAY-9101", "AG-09", "NovaTalent"],
    },
    {
        "id": "eval_05_slack",
        "category": "Slack Retrieval",
        "query": "What did the team discuss in Slack about moderation?",
        "expected_source_types": ["slack"],
        "expected_substrings": ["[SLACK: SL-"],
        "expected_keywords": ["moderation"],
    },
    {
        "id": "eval_06_logs",
        "category": "Log Investigation",
        "query": "Find all critical security incidents including public bucket ACL exposures.",
        "expected_source_types": ["log", "sql"],
        "expected_substrings": ["cloud_acl_audit.json", "INC-2026-019"],
        "expected_keywords": ["SEV-1", "ACL"],
    },
    {
        "id": "eval_07_multisource_cdn",
        "category": "Multi-Source Reasoning",
        "query": "Summarize the CDN incident INC-2026-008 across postmortem documents, SQLite, and Slack.",
        "expected_source_types": ["document", "sql"],
        "expected_substrings": ["Incident_Postmortem_2026_008_CDN.pdf", "INC-2026-008"],
        "expected_keywords": ["Mumbai", "EMP-015"],
    },
    {
        "id": "eval_08_conflicting_financials",
        "category": "Conflicting / Comparative Info",
        "query": "Compare financial information and suspicious payment transactions across reports and payment logs.",
        "expected_source_types": ["document", "log", "sql"],
        "expected_substrings": ["payment_gateway.csv"],
        "expected_keywords": ["INR"],
    },
    {
        "id": "eval_09_missing_evidence",
        "category": "Missing Evidence / Out-of-Scope",
        "query": "What is MWI's cryptocurrency staking yield policy for 2028 on Mars?",
        "expected_source_types": [],
        "expected_substrings": [],
        "expected_keywords": [],
        "expect_insufficient": True,
    },
]


def evaluate_suite() -> Dict[str, Any]:
    if not vector_store.is_ready():
        raise RuntimeError("Index is not built. Run ingestion first.")

    report: List[Dict[str, Any]] = []
    retrieval_hits = 0
    citation_valid_total = 0
    citation_hallucinated_total = 0
    llm_answered_count = 0

    for case in EVAL_CASES:
        t0 = time.time()
        resp = run_rag_query(QueryRequest(query=case["query"], top_k=12))
        elapsed = round(time.time() - t0, 2)

        retrieved_blob = "\n".join(
            f"{s.citation} {s.filename or ''} {s.content}" for s in resp.sources
        )
        retrieved_types = {s.source_type for s in resp.sources}

        type_ok = all(t in retrieved_types for t in case["expected_source_types"])
        sub_ok = all(sub in retrieved_blob for sub in case["expected_substrings"])
        kw_ok = all(kw.lower() in retrieved_blob.lower() for kw in case["expected_keywords"])
        retrieval_pass = (type_ok and sub_ok and kw_ok) if not case.get("expect_insufficient") else True
        if retrieval_pass:
            retrieval_hits += 1

        # Verify all citations in answer exist in retrieved sources (hallucination check)
        valid_set = {s.citation.strip().lower() for s in resp.sources}
        cited_in_ans = [f"[{k}: {b.strip()}]" for k, b in CITATION_REGEX.findall(resp.answer)]
        hallucinated = [c for c in cited_in_ans if c.lower() not in valid_set]
        citation_valid_total += len(cited_in_ans) - len(hallucinated)
        citation_hallucinated_total += len(hallucinated)

        llm_status = resp.retrieval_metadata.get("llm_status")
        if llm_status == "ok":
            llm_answered_count += 1

        report.append(
            {
                "id": case["id"],
                "category": case["category"],
                "retrieval_pass": retrieval_pass,
                "sources_count": len(resp.sources),
                "verified_citations": len(resp.citations),
                "hallucinated_citations": hallucinated,
                "llm_status": llm_status,
                "latency_sec": elapsed,
            }
        )

    summary = {
        "total_cases": len(EVAL_CASES),
        "retrieval_accuracy": round(retrieval_hits / len(EVAL_CASES), 3),
        "llm_answered_cases": llm_answered_count,
        "valid_citations_count": citation_valid_total,
        "hallucinated_citations_count": citation_hallucinated_total,
        "citation_hallucination_rate": (
            round(citation_hallucinated_total / (citation_valid_total + citation_hallucinated_total), 3)
            if (citation_valid_total + citation_hallucinated_total) > 0
            else 0.0
        ),
        "results": report,
    }
    return summary


if __name__ == "__main__":
    out = evaluate_suite()
    print(json.dumps(out, indent=2))
