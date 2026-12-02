from __future__ import annotations

import re
import time
from typing import Any, Dict, List

from app.models import Citation, QueryRequest, QueryResponse, SourceEvidence
from app.rag.gemini_client import (
    GeminiConfigError,
    GeminiGenerationError,
    GeminiQuotaError,
    generate_grounded_answer,
    generate_sql_query,
)
from app.rag.log_analyzer import search_logs_fts
from app.rag.query_router import classify_and_route
from app.rag.retriever import hybrid_retrieve
from app.rag.sql_agent import (
    UnsafeSQLError,
    execute_generated_sql,
    get_schema_prompt_text,
    lookup_exact_sql_entities,
    run_deterministic_sql_patterns,
)

CITATION_REGEX = re.compile(r"\[(DOC|SQL|LOG|EMAIL|SLACK):\s*([^\]]+)\]")


def _deduplicate_evidences(
    items: List[Dict[str, Any]],
    max_items: int,
    intent: str = "multi_source",
) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    for item in items:
        sid = item["source_id"]
        existing = by_id.get(sid)
        if existing is None or (item.get("relevance_score") or 0.0) > (existing.get("relevance_score") or 0.0):
            by_id[sid] = item

    # Sort globally first
    sorted_all = sorted(by_id.values(), key=lambda x: x.get("relevance_score") or 0.0, reverse=True)

    # Cap repetitive rows from any single SQL table (unless pure sql_analytics)
    max_per_sql_table = 14 if intent == "sql_analytics" else 7
    table_counts: Dict[str, int] = {}
    capped: List[Dict[str, Any]] = []
    for item in sorted_all:
        if item["source_type"] == "sql":
            tbl = item.get("filename") or "sql"
            table_counts[tbl] = table_counts.get(tbl, 0) + 1
            if table_counts[tbl] > max_per_sql_table:
                continue
        capped.append(item)

    # Group by source_type and ensure multi-source diversity (round-robin top picks first)
    by_type: Dict[str, List[Dict[str, Any]]] = {}
    for item in capped:
        by_type.setdefault(item["source_type"], []).append(item)

    selected: List[Dict[str, Any]] = []
    selected_ids: set[str] = set()
    # Guarantee up to 3 top items from each available source type first
    for round_idx in range(3):
        for stype in ("document", "sql", "log", "email", "slack"):
            bucket = by_type.get(stype, [])
            if round_idx < len(bucket) and len(selected) < max_items:
                cand = bucket[round_idx]
                if cand["source_id"] not in selected_ids:
                    selected.append(cand)
                    selected_ids.add(cand["source_id"])

    # Fill remaining slots by relevance score
    for item in capped:
        if len(selected) >= max_items:
            break
        if item["source_id"] not in selected_ids:
            selected.append(item)
            selected_ids.add(item["source_id"])

    selected.sort(key=lambda x: x.get("relevance_score") or 0.0, reverse=True)
    return selected[:max_items]


def _extract_verified_citations(answer: str, evidences: List[Dict[str, Any]]) -> List[Citation]:
    """
    Match citations cited in the LLM answer against the retrieved evidences so
    only real, verified citations are returned as structured Citation objects.
    """
    ev_by_citation: Dict[str, Dict[str, Any]] = {}
    ev_by_lower: Dict[str, Dict[str, Any]] = {}
    for ev in evidences:
        exact = ev["citation"].strip()
        ev_by_citation[exact] = ev
        ev_by_lower[exact.lower()] = ev

    cited_tags = []
    for kind, body in CITATION_REGEX.findall(answer):
        tag = f"[{kind}: {body.strip()}]"
        if tag not in cited_tags:
            cited_tags.append(tag)

    citations: List[Citation] = []
    seen: set[str] = set()
    for tag in cited_tags:
        ev = ev_by_citation.get(tag) or ev_by_lower.get(tag.lower())
        if ev and ev["citation"].strip() not in seen:
            canonical = ev["citation"].strip()
            seen.add(canonical)
            citations.append(
                Citation(
                    citation=canonical,
                    source_type=ev["source_type"],
                    source_id=ev["source_id"],
                    filename=ev.get("filename"),
                    record_id=ev.get("record_id"),
                    page_number=ev.get("page_number"),
                    line_number=ev.get("line_number"),
                    timestamp_utc=ev.get("timestamp_utc"),
                )
            )
    return citations


def run_rag_query(request: QueryRequest) -> QueryResponse:
    t0 = time.time()
    plan = classify_and_route(request.query, include_sql=request.include_sql)

    all_evidences: List[Dict[str, Any]] = []
    executed_sqls: List[str] = []

    allowed_types = set(request.filters.source_types) if (request.filters and request.filters.source_types) else None

    # 1. Hybrid dense (FAISS) + sparse (BM25) + RRF + CrossEncoder reranking
    hybrid_hits = hybrid_retrieve(
        query=request.query,
        top_k=request.top_k,
        filters=request.filters,
        use_reranker=request.use_reranker,
        entities=plan.entities,
        preferred_sources=plan.preferred_sources,
    )
    all_evidences.extend(hybrid_hits)

    # 2. Structured SQLite retrieval (Read-only)
    if request.include_sql and (allowed_types is None or "sql" in allowed_types):
        if plan.entities:
            all_evidences.extend(lookup_exact_sql_entities(plan.entities))

        if plan.use_sql:
            det_rows, det_sqls = run_deterministic_sql_patterns(request.query)
            all_evidences.extend(det_rows)
            executed_sqls.extend(det_sqls)

            # Text-to-SQL via Gemini for general structured queries
            if not det_rows or plan.intent == "sql_analytics":
                schema_txt = get_schema_prompt_text()
                gen_sql = generate_sql_query(request.query, schema_txt)
                if gen_sql:
                    try:
                        sql_rows, safe_sql = execute_generated_sql(gen_sql)
                        all_evidences.extend(sql_rows[:25])
                        executed_sqls.append(safe_sql)
                    except UnsafeSQLError:
                        pass
                    except Exception:
                        pass

    # 3. Full 48k-line Log FTS5 & Forensic Analyzer
    if plan.use_logs and (allowed_types is None or "log" in allowed_types):
        log_hits = search_logs_fts(request.query, plan.entities, limit=16)
        all_evidences.extend(log_hits)

    # Deduplicate & construct balanced multi-source context window
    max_context = min(max(request.top_k + 8, 18), 28)
    context_evidences = _deduplicate_evidences(all_evidences, max_items=max_context, intent=plan.intent)

    # 4. Generate Grounded Answer with Gemini
    history_dicts = [{"role": m.role, "content": m.content} for m in request.history]
    try:
        gen_result = generate_grounded_answer(request.query, context_evidences, history_dicts)
        answer_text = gen_result["answer"]
        model_used = gen_result["model"]
        token_usage = gen_result["usage"]
        llm_status = "ok"
    except GeminiConfigError as e:
        answer_text = f"⚠️ **AI Configuration Required**: {e}"
        model_used = "unconfigured"
        token_usage = {}
        llm_status = "config_error"
    except GeminiQuotaError as e:
        answer_text = f"⚠️ **Gemini Quota Limit Reached**: {e}"
        model_used = "quota_exceeded"
        token_usage = {}
        llm_status = "quota_error"
    except GeminiGenerationError as e:
        answer_text = f"⚠️ **Generation Error**: {e}"
        model_used = "error"
        token_usage = {}
        llm_status = "generation_error"

    verified_citations = _extract_verified_citations(answer_text, context_evidences)
    cited_tag_set = {c.citation for c in verified_citations}
    sources_out = [
        SourceEvidence(
            source_id=ev["source_id"],
            citation=ev["citation"],
            source_type=ev["source_type"],
            title=ev["title"],
            filename=ev.get("filename"),
            record_id=ev.get("record_id"),
            page_number=ev.get("page_number"),
            line_number=ev.get("line_number"),
            timestamp_utc=ev.get("timestamp_utc"),
            content=ev["content"],
            relevance_score=ev.get("relevance_score"),
            metadata={
                **(ev.get("metadata", {}) or {}),
                "evidence_status": "cited" if ev["citation"].strip() in cited_tag_set else "retrieved",
            },
        )
        for ev in context_evidences
    ]

    latency_ms = round((time.time() - t0) * 1000, 1)
    return QueryResponse(
        answer=answer_text,
        citations=verified_citations,
        sources=sources_out,
        retrieval_metadata={
            "intent": plan.intent,
            "entities_detected": plan.entities,
            "sql_queries_executed": executed_sqls,
            "total_candidates_retrieved": len(all_evidences),
            "sources_used_count": len(sources_out),
            "verified_citations_count": len(verified_citations),
            "model": model_used,
            "llm_status": llm_status,
            "token_usage": token_usage,
            "latency_ms": latency_ms,
        },
        conversation_id=request.conversation_id,
    )
