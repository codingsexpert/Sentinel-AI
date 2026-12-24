# SentinelAI

**Evidence-First Video Intelligence & Incident Triage Platform**

SentinelAI turns CCTV/uploaded video clips into **verified, policy-grounded, evidence-backed incidents** for human review — prioritizing precision, cost efficiency, explainability, and privacy over noisy raw alerts.

> **Responsible Scope:** SentinelAI is a decision-support triage system. It includes **no billing/payments** and **no facial recognition, identity matching, emotion detection, or intent inference**.

## Core Engineering Pillars

1. **3-Stage Motion-Gated Cascade:** OpenCV motion gate → CPU-friendly ONNX YOLO11n + ByteTrack → 1 timestamped storyboard VLM call per deduplicated incident.
2. **Real CV Rule Craft:** Footpoint (`bottom-center`) polygon containment, directional virtual tripwires, dwell-time + hysteresis + cooldown deduplication, and FFmpeg pre/post-event clip trimming.
3. **Hybrid Search RAG + Cyclic LangGraph:** Supabase Postgres `pgvector` (HNSW) + `tsvector` (GIN) fused with **Reciprocal Rank Fusion (RRF)**, plus a conditional retry LangGraph with deterministic `evidence_id` & timestamp verification.
4. **Reproducible Benchmarks (`eval/`):** Automated evaluation harness comparing baseline vs SentinelAI across CV accuracy, RAG retrieval, grounding rate, latency, and cost.

## Repository Structure

```text
Sentinel-AI/
├── frontend/             # Next.js (App Router) + React + TypeScript + Tailwind
├── backend/              # Python + FastAPI + ONNX CV + Hybrid RAG + LangGraph
├── supabase/migrations/  # Versioned PostgreSQL schema, Hybrid RRF RPC & RLS
├── eval/                 # Reproducible CV, Hybrid RAG & VLM grounding benchmarks
├── sample_data/          # Licensed/synthetic demo clips & sample SOPs
├── docs/                 # Architecture overview & ADRs
└── skill.md              # Phase-wise project guide & exit criteria
```

## Build Roadmap

- [x] **Phase 0:** Repo audit, architecture docs, ADRs, env templates
- [ ] **Phase 1:** Foundation — FastAPI, Next.js, Supabase Auth & 2-org RLS
- [ ] **Phase 2:** Cameras, secure video upload, job tracking & interactive Zone/Tripwire Drawer
- [ ] **Phase 3:** 3-Stage CV pipeline (Motion Gate, ONNX YOLO + ByteTrack, Rules, Evidence Builder)
- [ ] **Phase 4:** Operations dashboard, timeline scrubber, cost funnel card, review flow & `/demo` mode
- [ ] **Phase 5:** Hybrid RAG (`pgvector` + `tsvector` + RRF) & replaceable VLM adapter
- [ ] **Phase 6:** Cyclic LangGraph workflow & deterministic grounding verifier
- [ ] **Phase 7:** `eval/` benchmark suite & `/benchmarks` page
- [ ] **Phase 8:** Split deployment (Vercel + Docker + Supabase), hardening & portfolio demo

## Local Development Prerequisites

- Python 3.11+ (uses `uv` or `venv`)
- Node.js 20+ (`npm` / `pnpm`)
- FFmpeg (recommended for Phase 3 pre/post-event clip trimming)
- Hosted Supabase project (or local Supabase CLI) — Docker is **not** required for local dev.

Copy `.env.example` values into `frontend/.env.local` and `backend/.env` before running services.

## Benchmarks

_Will be populated strictly with measured outputs from `eval/` in Phase 7._
