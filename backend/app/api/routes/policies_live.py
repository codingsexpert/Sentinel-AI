from __future__ import annotations

from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.agents.prompt_guard import scan_prompt_injection
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.rag.gemini_embeddings import (
    embed_text_gemini,
    rerank_policy_chunks_gemini,
    should_skip_reranker,
)

router = APIRouter(prefix="/policies", tags=["hybrid rag live"])
_rag_ip_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
_rag_global_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
_rag_http_client: httpx.AsyncClient | None = None


def _get_rag_client() -> httpx.AsyncClient:
    global _rag_http_client
    if _rag_http_client is None or _rag_http_client.is_closed:
        _rag_http_client = httpx.AsyncClient(
            timeout=15.0,
            limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
        )
    return _rag_http_client


async def close_rag_http_client() -> None:
    global _rag_http_client
    if _rag_http_client is not None and not _rag_http_client.is_closed:
        await _rag_http_client.aclose()
        _rag_http_client = None


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


class LiveHybridSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=400)
    organization_id: UUID | None = None
    top_k: int = Field(default=3, ge=1, le=10)
    use_reranker: bool = True


class LiveHybridSearchResult(BaseModel):
    chunk_id: str
    policy_id: str
    policy_title: str
    policy_code: str
    content: str
    vector_rank: int | None = None
    fts_rank: int | None = None
    rrf_score: float
    rerank_position: int | None = None
    prompt_injection_flagged: bool = False


class LiveHybridSearchResponse(BaseModel):
    source: str
    embedding_model: str
    embedding_cache_hit: bool = False
    reranker_used: bool
    reranker_skipped_reason: str | None = None
    query_injection_safe: bool
    matched_injection_rules: list[str]
    results: list[LiveHybridSearchResult]


def _supabase_headers(settings: Settings) -> dict[str, str]:
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Content-Type": "application/json",
    }
    if not settings.supabase_service_role_key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {settings.supabase_service_role_key}"
    return headers


@router.post("/hybrid-search", response_model=LiveHybridSearchResponse)
async def live_hybrid_policy_search(
    payload: LiveHybridSearchRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> LiveHybridSearchResponse:
    """2-stage live Hybrid RAG: Gemini 768-dim embedding -> Supabase RRF -> Flash-Lite rerank."""
    _rag_ip_limiter.check(_client_ip(request))
    _rag_global_limiter.check("rag-global")
    guard = scan_prompt_injection(payload.query)
    if not settings.supabase_configured or not settings.embedding_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase or Gemini embedding credentials are not configured.",
        )

    headers = _supabase_headers(settings)
    base_rest = f"{settings.supabase_url.rstrip('/')}/rest/v1"

    client = _get_rag_client()
    org_id = str(payload.organization_id) if payload.organization_id else None
    if not org_id:
        # Resolve default demo org if caller didn't specify one
        try:
            org_res = await client.get(
                f"{base_rest}/organizations",
                headers=headers,
                params={"is_demo": "eq.true", "select": "id", "limit": "1"},
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to reach policy database. Please try again.",
            ) from exc
        if org_res.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Policy database lookup failed ({org_res.status_code}).",
            )
        try:
            rows = org_res.json() or []
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unexpected response from policy database.",
            ) from exc
        if not rows:
            return LiveHybridSearchResponse(
                source="supabase_hybrid_rpc",
                embedding_model=settings.embedding_model or "gemini-embedding-001",
                reranker_used=False,
                query_injection_safe=guard.is_safe,
                matched_injection_rules=guard.matched_rules,
                results=[],
            )
        org_id = rows[0]["id"]

    embed_model = settings.embedding_model or "gemini-embedding-001"
    try:
        query_vec, embed_cache_hit = await embed_text_gemini(
            text=guard.sanitized_text,
            api_key=settings.embedding_api_key,
            model_name=embed_model,
            dimensions=768,
        )
    except Exception as exc:
        msg = str(exc)
        code = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg
            else status.HTTP_502_BAD_GATEWAY
        )
        raise HTTPException(
            status_code=code,
            detail=f"Embedding service failed: {msg[:200]}",
        ) from exc

    try:
        rpc_res = await client.post(
            f"{base_rest}/rpc/match_policy_chunks_hybrid",
            headers=headers,
            json={
                "target_org_id": org_id,
                "query_text": guard.sanitized_text,
                "query_embedding": query_vec,
                "match_count": max(payload.top_k * 3, 6) if payload.use_reranker else payload.top_k,
                "rrf_k": 60,
            },
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Policy search database request timed out. Please retry.",
        ) from exc
    if rpc_res.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Supabase hybrid RPC failed ({rpc_res.status_code}).",
        )
    try:
        candidates = rpc_res.json() or []
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unexpected response from policy search RPC.",
        ) from exc

    reranked = candidates[: payload.top_k]
    reranker_used = False
    reranker_skipped_reason: str | None = None
    if payload.use_reranker and settings.vlm_api_key:
        skip_reason = should_skip_reranker(candidates, dominance_ratio=1.25)
        if skip_reason is not None:
            reranker_skipped_reason = skip_reason
        else:
            reranked = await rerank_policy_chunks_gemini(
                query=guard.sanitized_text,
                candidates=candidates,
                api_key=settings.vlm_api_key,
                top_k=payload.top_k,
            )
            reranker_used = True
    elif not payload.use_reranker:
        reranker_skipped_reason = "disabled_by_request"
    else:
        reranker_skipped_reason = "missing_vlm_key"

    output: list[LiveHybridSearchResult] = []
    for row in reranked:
        doc_guard = scan_prompt_injection(str(row.get("content", "")))
        output.append(
            LiveHybridSearchResult(
                chunk_id=str(row["chunk_id"]),
                policy_id=str(row["policy_id"]),
                policy_title=str(row["policy_title"]),
                policy_code=str(row.get("policy_code", "")),
                content=doc_guard.sanitized_text,
                vector_rank=row.get("vector_rank"),
                fts_rank=row.get("fts_rank"),
                rrf_score=round(float(row.get("rrf_score", 0.0)), 6),
                rerank_position=row.get("rerank_position"),
                prompt_injection_flagged=not doc_guard.is_safe,
            )
        )

    return LiveHybridSearchResponse(
        source="supabase_hybrid_rpc",
        embedding_model=embed_model,
        embedding_cache_hit=embed_cache_hit,
        reranker_used=reranker_used,
        reranker_skipped_reason=reranker_skipped_reason,
        query_injection_safe=guard.is_safe,
        matched_injection_rules=guard.matched_rules,
        results=output,
    )
