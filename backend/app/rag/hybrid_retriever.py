from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID, uuid4

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def chunk_policy_text(
    text: str,
    *,
    max_chars: int = 420,
    overlap_chars: int = 60,
) -> list[str]:
    """Paragraph/section-aware policy chunker keeping SOP context intact."""
    cleaned = text.strip()
    if not cleaned:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    chunks: list[str] = []
    buffer = ""
    for para in paragraphs:
        if len(buffer) + len(para) + 2 <= max_chars:
            buffer = f"{buffer}\n\n{para}".strip()
        else:
            if buffer:
                chunks.append(buffer)
            if len(para) <= max_chars:
                overlap = buffer[-overlap_chars:].strip() if buffer and overlap_chars > 0 else ""
                buffer = f"{overlap} {para}".strip() if overlap else para
            else:
                step = max(1, max_chars - overlap_chars)
                for start in range(0, len(para), step):
                    piece = para[start : start + max_chars].strip()
                    if piece:
                        chunks.append(piece)
                buffer = ""
    if buffer:
        chunks.append(buffer)
    return chunks


class EmbeddingProvider(Protocol):
    dimensions: int

    def embed(self, text: str) -> list[float]: ...


class HashEmbeddingProvider:
    """Deterministic lightweight bag-of-words hashed embedding for offline/CI tests.

    NOT a semantic neural embedding model — replace with Gemini/OpenAI embeddings in prod.
    """

    def __init__(self, dimensions: int = 128) -> None:
        self.dimensions = dimensions

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for tok in tokenize(text):
            digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=4).digest()
            idx = int.from_bytes(digest, "big") % self.dimensions
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def lexical_score(query: str, document: str) -> float:
    """Exact-term + code-friendly lexical scoring (approximates Postgres ts_rank_cd)."""
    q_tokens = tokenize(query)
    if not q_tokens:
        return 0.0
    d_tokens = tokenize(document)
    if not d_tokens:
        return 0.0
    d_set = set(d_tokens)
    q_lower = query.lower()
    doc_lower = document.lower()

    score = 0.0
    for tok in set(q_tokens):
        if tok in d_set:
            # Bonus for exact identifiers containing digits/hyphens (e.g., SOP-104, 22:00)
            bonus = 2.5 if any(ch.isdigit() for ch in tok) or "-" in tok else 1.0
            score += bonus * (1.0 + math.log1p(d_tokens.count(tok)))
    if len(q_lower) >= 4 and q_lower in doc_lower:
        score += 3.0
    return score


@dataclass
class PolicyDocument:
    id: UUID
    organization_id: UUID
    title: str
    policy_code: str
    content: str
    version: int = 1
    is_active: bool = True


@dataclass
class PolicyChunkRecord:
    id: UUID
    policy_id: UUID
    organization_id: UUID
    policy_title: str
    policy_code: str
    chunk_index: int
    content: str
    embedding: list[float]
    is_active: bool = True
    metadata: dict = field(default_factory=dict)
    # Precomputed at index time to eliminate regex & norm overhead on queries
    search_text_lower: str = ""
    token_counts: dict[str, int] = field(default_factory=dict)
    embedding_norm: float = 0.0


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: UUID
    policy_id: UUID
    policy_title: str
    policy_code: str
    content: str
    vector_rank: int | None
    fts_rank: int | None
    vector_score: float
    fts_score: float
    rrf_score: float


class HybridPolicyRetriever:
    """Tenant-isolated Hybrid Search retriever fusing vector + lexical via RRF."""

    def __init__(
        self,
        embedder: EmbeddingProvider | None = None,
        rrf_k: int = 60,
        min_rrf_threshold: float = 0.0,
    ) -> None:
        self.embedder = embedder or HashEmbeddingProvider()
        self.rrf_k = rrf_k
        self.min_rrf_threshold = min_rrf_threshold
        self.policies: dict[UUID, PolicyDocument] = {}
        self.chunks: list[PolicyChunkRecord] = []

    def index_policy(self, policy: PolicyDocument) -> int:
        self.policies[policy.id] = policy
        # Replace previous chunks for this policy
        self.chunks = [c for c in self.chunks if c.policy_id != policy.id]
        pieces = chunk_policy_text(policy.content)
        for idx, piece in enumerate(pieces):
            enriched = f"{policy.policy_code} {policy.title}: {piece}".strip()
            emb = self.embedder.embed(enriched)
            norm = math.sqrt(sum(v * v for v in emb))
            self.chunks.append(
                PolicyChunkRecord(
                    id=uuid4(),
                    policy_id=policy.id,
                    organization_id=policy.organization_id,
                    policy_title=policy.title,
                    policy_code=policy.policy_code,
                    chunk_index=idx,
                    content=piece,
                    embedding=emb,
                    is_active=policy.is_active,
                    metadata={"version": policy.version},
                    search_text_lower=enriched.lower(),
                    token_counts=dict(Counter(tokenize(enriched))),
                    embedding_norm=norm,
                )
            )
        return len(pieces)

    def search(
        self,
        *,
        organization_id: UUID,
        query: str,
        top_k: int = 5,
        mode: str = "hybrid",
    ) -> list[RetrievedChunk]:
        """Search strictly within `organization_id` and active policies."""
        pool = [
            c
            for c in self.chunks
            if c.organization_id == organization_id and c.is_active
        ]
        if not pool or not query.strip():
            return []

        q_vec = self.embedder.embed(query)
        q_norm = math.sqrt(sum(v * v for v in q_vec))
        q_tokens = set(tokenize(query))
        q_lower = query.lower()

        vec_scored = []
        fts_scored = []
        for c in pool:
            if q_norm > 0.0 and c.embedding_norm > 0.0 and len(q_vec) == len(c.embedding):
                v_score = sum(x * y for x, y in zip(q_vec, c.embedding, strict=True)) / (
                    q_norm * c.embedding_norm
                )
            else:
                v_score = 0.0
            vec_scored.append((c, v_score))

            if c.token_counts and q_tokens:
                f_score = 0.0
                for tok in q_tokens:
                    cnt = c.token_counts.get(tok, 0)
                    if cnt:
                        bonus = 2.5 if any(ch.isdigit() for ch in tok) or "-" in tok else 1.0
                        f_score += bonus * (1.0 + math.log1p(cnt))
                if len(q_lower) >= 4 and q_lower in c.search_text_lower:
                    f_score += 3.0
            else:
                f_score = lexical_score(query, f"{c.policy_code} {c.policy_title} {c.content}")
            fts_scored.append((c, f_score))

        vec_scored.sort(key=lambda pair: pair[1], reverse=True)
        fts_scored.sort(key=lambda pair: pair[1], reverse=True)

        vec_ranks = {c.id: rank for rank, (c, score) in enumerate(vec_scored, start=1) if score > 0}
        vec_scores = {c.id: score for c, score in vec_scored}
        fts_ranks = {c.id: rank for rank, (c, score) in enumerate(fts_scored, start=1) if score > 0}
        fts_scores = {c.id: score for c, score in fts_scored}

        chunk_by_id = {c.id: c for c in pool}
        results: list[RetrievedChunk] = []

        for cid, chunk in chunk_by_id.items():
            vr = vec_ranks.get(cid)
            fr = fts_ranks.get(cid)
            if mode == "vector":
                if vr is None:
                    continue
                score = vec_scores.get(cid, 0.0)
            elif mode == "fts":
                if fr is None:
                    continue
                score = fts_scores.get(cid, 0.0)
            else:
                v_contrib = 1.0 / (self.rrf_k + vr) if vr is not None else 0.0
                f_contrib = 1.0 / (self.rrf_k + fr) if fr is not None else 0.0
                score = v_contrib + f_contrib
                if score <= self.min_rrf_threshold:
                    continue
            results.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    policy_id=chunk.policy_id,
                    policy_title=chunk.policy_title,
                    policy_code=chunk.policy_code,
                    content=chunk.content,
                    vector_rank=vr,
                    fts_rank=fr,
                    vector_score=round(vec_scores.get(cid, 0.0), 4),
                    fts_score=round(fts_scores.get(cid, 0.0), 4),
                    rrf_score=round(score, 6),
                )
            )

        results.sort(key=lambda item: item.rrf_score, reverse=True)
        return results[:top_k]
