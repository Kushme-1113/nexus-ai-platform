import hashlib
import json
import re
from typing import Any

from app.core.db import get_db_conn
from app.core.redis_client import cache_client
from app.services.embedding_service import embed_query
from app.services.guardrail_service import allowed_roles_for_member, sanitize_chunk_for_context

_WORD_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "what", "how", "when", "where",
    "who", "why", "are", "was", "were", "from", "into", "about", "your", "our",
    "can", "you", "does", "have", "has", "will", "should", "could", "tell",
}


def _query_terms(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS}


def hybrid_search(
    *,
    workspace_id: str,
    member_role: str,
    query: str,
    top_k: int = 5,
) -> list[dict[str, Any]]:
    allowed_roles = allowed_roles_for_member(member_role)
    cache_key = (
        f"retrieval:{workspace_id}:{member_role}:{top_k}:"
        f"{hashlib.sha256(query.strip().lower().encode('utf-8')).hexdigest()[:16]}"
    )
    cached = cache_client.get(cache_key)
    if cached:
        return json.loads(cached)

    q_vec = embed_query(query)
    vec_str = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"
    q_terms = _query_terms(query)
    candidate_limit = max(top_k * 4, 15)

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            # 1. Dense pgvector cosine retrieval
            cur.execute(
                """
                SELECT dc.id, dc.document_id, d.title AS document_title, d.filename,
                       dc.chunk_index, dc.content, dc.min_role,
                       1 - (dc.embedding <=> %s::vector) AS vector_score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                WHERE dc.workspace_id = %s
                  AND dc.min_role = ANY(%s)
                  AND d.min_role = ANY(%s)
                ORDER BY dc.embedding <=> %s::vector ASC
                LIMIT %s
                """,
                (vec_str, workspace_id, allowed_roles, allowed_roles, vec_str, candidate_limit),
            )
            vec_rows = [dict(r) for r in cur.fetchall()]

            # 2. Sparse keyword search using PostgreSQL full-text tsvector
            cur.execute(
                """
                SELECT dc.id, dc.document_id, d.title AS document_title, d.filename,
                       dc.chunk_index, dc.content, dc.min_role,
                       ts_rank_cd(dc.tsv, websearch_to_tsquery('english', %s)) AS kw_score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                WHERE dc.workspace_id = %s
                  AND dc.min_role = ANY(%s)
                  AND d.min_role = ANY(%s)
                  AND dc.tsv @@ websearch_to_tsquery('english', %s)
                ORDER BY kw_score DESC
                LIMIT %s
                """,
                (query, workspace_id, allowed_roles, allowed_roles, query, candidate_limit),
            )
            kw_rows = [dict(r) for r in cur.fetchall()]

    # Reciprocal Rank Fusion (k=60) + lexical coverage verification
    rrf_k = 60.0
    fused: dict[str, dict[str, Any]] = {}

    for rank, row in enumerate(vec_rows, start=1):
        cid = str(row["id"])
        entry = fused.setdefault(
            cid,
            {
                "chunk_id": cid,
                "document_id": str(row["document_id"]),
                "document_title": row["document_title"],
                "filename": row["filename"],
                "chunk_index": row["chunk_index"],
                "content": sanitize_chunk_for_context(row["content"]),
                "min_role": row["min_role"],
                "vector_score": float(row["vector_score"]),
                "keyword_score": 0.0,
                "rrf_score": 0.0,
            },
        )
        entry["vector_score"] = float(row["vector_score"])
        entry["rrf_score"] += 1.0 / (rrf_k + rank)

    for rank, row in enumerate(kw_rows, start=1):
        cid = str(row["id"])
        entry = fused.setdefault(
            cid,
            {
                "chunk_id": cid,
                "document_id": str(row["document_id"]),
                "document_title": row["document_title"],
                "filename": row["filename"],
                "chunk_index": row["chunk_index"],
                "content": sanitize_chunk_for_context(row["content"]),
                "min_role": row["min_role"],
                "vector_score": 0.0,
                "keyword_score": float(row["kw_score"]),
                "rrf_score": 0.0,
            },
        )
        entry["keyword_score"] = float(row["kw_score"])
        entry["rrf_score"] += 1.0 / (rrf_k + rank)

    results = list(fused.values())
    for item in results:
        doc_terms = _query_terms(item["content"] + " " + item["document_title"])
        overlap = len(q_terms & doc_terms) / max(1, len(q_terms)) if q_terms else 0.0
        item["lexical_overlap"] = round(overlap, 4)
        item["combined_score"] = round(
            item["rrf_score"] * 10.0 + item["vector_score"] * 0.45 + overlap * 0.55, 4
        )

    results.sort(key=lambda x: x["combined_score"], reverse=True)
    top_results = results[:top_k]
    cache_client.set(cache_key, json.dumps(top_results), ttl_seconds=120)
    return top_results
