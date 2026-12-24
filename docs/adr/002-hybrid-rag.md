# ADR 002: Hybrid Search RAG (`pgvector` + `tsvector` + RRF)

- **Status:** Accepted
- **Date:** 2026-12-24

## Context
Security policies contain both conceptual language ("unauthorized entry after hours") and exact identifiers (`SOP-104`, `Zone B`, `22:00-06:00`). Pure dense vector search (`pgvector`) often misses exact SOP codes, zone labels, and time windows.

## Decision
Implement **Hybrid Search** directly inside Supabase PostgreSQL using:
- **Vector Search:** `pgvector` cosine distance (`HNSW` index)
- **Lexical Search:** Generated `tsvector` full-text search (`GIN` index)
- **Fusion:** Reciprocal Rank Fusion (`RRF = 1/(k + rank_vec) + 1/(k + rank_fts)`, default `k=60`) inside one RPC scoped by `organization_id` and `is_active = true`.

## Consequences
- **Positive:** Zero extra infrastructure (no separate vector DB or Elasticsearch), higher retrieval recall on mixed exact/semantic policy queries, and strict tenant isolation at the SQL layer.
- **Trade-off:** Requires matching embedding dimensions across ingestion and query providers; mitigated by tracking embedding metadata per chunk and keeping `eval/run_rag_eval.py` for verification.
