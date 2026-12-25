from __future__ import annotations

import hashlib
import json
import time
from collections import OrderedDict

import httpx

_embed_client: httpx.AsyncClient | None = None
# Bounded LRU TTL cache for normalized query embeddings (zero cost on repeat SOP lookups)
_embed_cache: OrderedDict[str, tuple[list[float], float]] = OrderedDict()
_EMBED_CACHE_MAX = 128
_EMBED_CACHE_TTL_SEC = 600.0


def _get_client() -> httpx.AsyncClient:
    global _embed_client
    if _embed_client is None or _embed_client.is_closed:
        _embed_client = httpx.AsyncClient(
            timeout=15.0,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _embed_client


async def close_embedding_client() -> None:
    global _embed_client
    if _embed_client is not None and not _embed_client.is_closed:
        await _embed_client.aclose()
        _embed_client = None


def clear_embedding_cache() -> None:
    _embed_cache.clear()


def should_skip_reranker(candidates: list[dict], dominance_ratio: float = 1.25) -> str | None:
    """Skip paid Stage-2 LLM reranker when Stage-1 Hybrid RRF already has a clear winner."""
    if len(candidates) <= 1:
        return "single_candidate"
    top1 = float(candidates[0].get("rrf_score", 0.0))
    top2 = float(candidates[1].get("rrf_score", 0.0))
    if top2 <= 0.0 and top1 > 0.0:
        return "clear_rrf_winner"
    if top2 > 0.0 and (top1 / top2) >= dominance_ratio:
        return f"score_gap_{top1 / top2:.2f}x"
    return None


async def embed_text_gemini(
    *,
    text: str,
    api_key: str,
    model_name: str = "gemini-embedding-001",
    dimensions: int = 768,
) -> tuple[list[float], bool]:
    """Generate (or return cached) 768-dim neural embedding matching pgvector vector(768).

    Returns (vector, cache_hit).
    """
    if not api_key:
        raise RuntimeError("EMBEDDING_API_KEY is not configured.")

    normalized = " ".join(text.strip().lower().split())[:6000]
    cache_key = hashlib.sha256(f"{model_name}|{dimensions}|{normalized}".encode()).hexdigest()
    now = time.monotonic()
    cached = _embed_cache.get(cache_key)
    if cached is not None and now < cached[1]:
        _embed_cache.move_to_end(cache_key)
        return cached[0], True

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent"
    payload = {
        "content": {"parts": [{"text": text[:6000]}]},
        "outputDimensionality": dimensions,
    }
    client = _get_client()
    resp = await client.post(
        url,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini embedding HTTP {resp.status_code}: {resp.text[:250]}")
    values = (resp.json().get("embedding") or {}).get("values") or []
    if len(values) != dimensions:
        raise RuntimeError(f"Unexpected embedding length {len(values)} (expected {dimensions}).")
    vec = [float(v) for v in values]

    _embed_cache[cache_key] = (vec, now + _EMBED_CACHE_TTL_SEC)
    _embed_cache.move_to_end(cache_key)
    while len(_embed_cache) > _EMBED_CACHE_MAX:
        _embed_cache.popitem(last=False)
    return vec, False


async def rerank_policy_chunks_gemini(
    *,
    query: str,
    candidates: list[dict],
    api_key: str,
    top_k: int = 3,
    model_name: str = "gemini-3.5-flash-lite",
) -> list[dict]:
    """Stage-2 lightweight LLM reranker over Hybrid RRF candidates."""
    if len(candidates) <= 1 or not api_key:
        return candidates[:top_k]

    compact = [
        {
            "idx": i,
            "code": c.get("policy_code", ""),
            "title": c.get("policy_title", ""),
            "text": str(c.get("content", ""))[:260],
        }
        for i, c in enumerate(candidates)
    ]
    prompt = (
        f"Rank these security policy excerpts by relevance to query: {query!r}. "
        'Return JSON ONLY: {"order": [idx, ...]} (most relevant first).\n'
        f"{json.dumps(compact)}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "maxOutputTokens": 120,
        },
    }
    try:
        client = _get_client()
        resp = await client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code != 200:
            return candidates[:top_k]
        parts = (
            (resp.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
        )
        raw = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if raw.startswith("```"):
            raw = raw.strip("`").removeprefix("json").strip()
        order = json.loads(raw).get("order") or []
        seen: set[int] = set()
        reranked: list[dict] = []
        for idx in order:
            if isinstance(idx, int) and 0 <= idx < len(candidates) and idx not in seen:
                seen.add(idx)
                item = dict(candidates[idx])
                item["rerank_position"] = len(reranked) + 1
                reranked.append(item)
        for i, c in enumerate(candidates):
            if i not in seen:
                reranked.append(dict(c))
        return reranked[:top_k]
    except Exception:
        return candidates[:top_k]
