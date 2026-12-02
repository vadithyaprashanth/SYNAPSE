from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.models import QueryFilters
from app.rag.embeddings import get_embedding_model, get_reranker_model, tokenize_for_bm25
from app.rag.vector_store import vector_store


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _exact_chunk_matches(entities: Dict[str, List[str]], limit: int = 20) -> List[int]:
    if not entities or not vector_store.chunks_db_path.exists():
        return []
    flat_ids: List[str] = []
    for vals in entities.values():
        flat_ids.extend(vals)
    if not flat_ids:
        return []

    conn = vector_store._chunks_conn()
    matched_indices: List[int] = []
    try:
        for eid in flat_ids[:10]:
            rows = conn.execute(
                "SELECT vec_idx FROM chunks WHERE record_id = ? OR content LIKE ? LIMIT ?",
                (eid, f"%{eid}%", limit),
            ).fetchall()
            for r in rows:
                matched_indices.append(int(r["vec_idx"]))
    finally:
        conn.close()
    return matched_indices


def hybrid_retrieve(
    query: str,
    top_k: int = 12,
    filters: Optional[QueryFilters] = None,
    use_reranker: bool = True,
    entities: Optional[Dict[str, List[str]]] = None,
    preferred_sources: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    if not vector_store.is_ready():
        return []
    vector_store.ensure_loaded()

    faiss_index = vector_store._faiss_index
    bm25 = vector_store._bm25
    if faiss_index is None or bm25 is None:
        return []

    total_docs = faiss_index.ntotal
    if total_docs == 0:
        return []

    candidate_pool = min(max(top_k * 4, 48), total_docs)

    # 1. Dense FAISS search
    embed_model = get_embedding_model()
    q_vec = embed_model.encode([query], normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)
    dense_scores, dense_indices = faiss_index.search(q_vec, candidate_pool)
    dense_ranks: Dict[int, int] = {}
    for rank, idx in enumerate(dense_indices[0], start=1):
        if idx >= 0:
            dense_ranks[int(idx)] = rank

    # 2. BM25 keyword search
    q_tokens = tokenize_for_bm25(query)
    bm25_scores = bm25.get_scores(q_tokens) if q_tokens else np.zeros(total_docs)
    top_bm25_indices = np.argsort(bm25_scores)[::-1][:candidate_pool]
    bm25_ranks: Dict[int, int] = {}
    for rank, idx in enumerate(top_bm25_indices, start=1):
        if bm25_scores[idx] > 0:
            bm25_ranks[int(idx)] = rank

    # 3. Exact ID chunk matches
    exact_indices = set(_exact_chunk_matches(entities or {}))

    # 4. Reciprocal Rank Fusion (RRF)
    k_rrf = 60.0
    candidate_ids = set(dense_ranks.keys()) | set(bm25_ranks.keys()) | exact_indices
    rrf_scores: Dict[int, float] = {}
    for idx in candidate_ids:
        score = 0.0
        if idx in dense_ranks:
            score += 1.0 / (k_rrf + dense_ranks[idx])
        if idx in bm25_ranks:
            score += 1.0 / (k_rrf + bm25_ranks[idx])
        if idx in exact_indices:
            score += 0.035  # Boost exact identifier hits
        rrf_scores[idx] = score

    # Fetch top 60 for filtering and reranking
    pre_sorted = sorted(rrf_scores.keys(), key=lambda i: rrf_scores[i], reverse=True)[:60]
    chunks_map = vector_store.get_chunks_by_indices(pre_sorted)

    filtered_chunks: List[Dict[str, Any]] = []
    allowed_types = set(filters.source_types) if (filters and filters.source_types) else None
    date_from = filters.date_from if filters else None
    date_to = filters.date_to if filters else None

    for idx in pre_sorted:
        chunk = chunks_map.get(idx)
        if not chunk:
            continue
        if allowed_types and chunk["source_type"] not in allowed_types:
            continue
        ts = chunk.get("timestamp_utc")
        if date_from and ts and ts < date_from:
            continue
        if date_to and ts and ts > date_to:
            continue

        pref_bonus = 0.004 if (preferred_sources and chunk["source_type"] in preferred_sources) else 0.0
        chunk["rrf_score"] = rrf_scores[idx] + pref_bonus
        chunk["is_exact_match"] = idx in exact_indices
        filtered_chunks.append(chunk)

    rerank_pool = filtered_chunks[: max(top_k * 2, 24)]
    if not rerank_pool:
        return []

    # 5. Cross-Encoder Reranking
    if use_reranker and len(rerank_pool) > 1:
        reranker = get_reranker_model()
        pairs = [(query, c["search_text"][:1400]) for c in rerank_pool]
        raw_logits = reranker.predict(pairs, show_progress_bar=False)
        for chunk, logit in zip(rerank_pool, raw_logits):
            ce_prob = _sigmoid(float(logit))
            exact_boost = 0.15 if chunk.get("is_exact_match") else 0.0
            chunk["relevance_score"] = round(min(1.0, 0.85 * ce_prob + 0.15 * min(1.0, chunk["rrf_score"] * 20) + exact_boost), 4)
        rerank_pool.sort(key=lambda c: c["relevance_score"], reverse=True)
    else:
        for chunk in rerank_pool:
            chunk["relevance_score"] = round(min(1.0, chunk["rrf_score"] * 25), 4)
        rerank_pool.sort(key=lambda c: c["relevance_score"], reverse=True)

    return rerank_pool[:top_k]
