<div align="center">

# SentinelAI

**Evidence-First Video Intelligence & Incident Triage Platform**

Turns live camera feeds and uploaded video clips into **verified, policy-grounded, evidence-backed incidents** for human review — engineered for **low latency, tight FinOps cost control, multi-tenant security, and zero hallucinations**.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Vercel-000000?style=flat-square&logo=vercel)](https://sentinel-ai-eight-pearl.vercel.app)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?style=flat-square&logo=nextdotjs)](https://nextjs.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.12-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector%20%2B%20RLS-3FCF8E?style=flat-square&logo=supabase)](https://supabase.com)
[![Gemini 3.5](https://img.shields.io/badge/Gemini-3.5%20Flash--Lite-4285F4?style=flat-square&logo=google)](https://ai.google.dev)
[![Tests](https://img.shields.io/badge/pytest-33%20passed-22C55E?style=flat-square)](backend/tests/)

**[Live App](https://sentinel-ai-eight-pearl.vercel.app)** · **[Architecture](docs/architecture.md)** · **[Demo Walkthrough](docs/demo_script.md)** · **[ADRs](docs/adr/)** · **[Benchmarks](#-benchmarks--measured-results)**

</div>

---

> **Responsible AI Scope:** SentinelAI is strictly a **human-in-the-loop decision-support tool**. It contains **no facial recognition, identity matching, emotion/demographic detection, intent inference, or payment/billing code**.

---

## Why SentinelAI?

Traditional CCTV analytics flood operators with noisy raw alerts and burn massive vision-LLM budgets sending every frame to cloud models. SentinelAI solves this with a **cost-first, evidence-first cascade**:

| Problem | SentinelAI Solution |
| --- | --- |
| High VLM API bills from redundant frames | Motion gate + ROI zone cropping + `MEDIA_RESOLUTION_LOW` + 2-tier SHA-256 / 64-bit `dHash` cache |
| False positives from head-overlap / shadows | Footpoint (`bottom-center`) polygon checks, directional tripwires, hysteresis, dwell-time & cooldown dedupe |
| Unreliable LLM policy summaries | Hybrid Search RAG (`pgvector` HNSW + `tsvector` GIN + RRF) + deterministic grounding verifier (`max_retries=2`) |
| Unprotected public AI endpoints | Per-IP & global sliding-window rate limits, payload caps, daily `$` budget kill-switch, prompt-injection guard |
| Operational opacity | Langfuse Cloud tracing + human Confirm/Dismiss feedback scores + correlation-ID structured JSON logs |

---

## System Architecture

```mermaid
flowchart TD
    UI["Next.js 15 Dashboard (Light / Dark Theme)\nLive Camera · Zone Drawer · Scrubber · Hybrid Search · Benchmarks"]
    GW["Unified Vercel Services Edge (Same-Origin, Zero CORS)"]
    API["FastAPI Backend (/api/v1)\nRate Limits · Budget Guard · RBAC · Magic-Byte Check · GZip"]

    S0["Stage 0: Motion Gate\n2 FPS browser / OpenCV skip"]
    S1["Stage 1: ONNX YOLO11n + ByteTrack\nFootpoint Polygon · Tripwire · Dwell · Cooldown"]
    ROI["FinOps Pre-Processor\nROI Zone Crop (+20% margin) · SHA-256 + dHash64 Cache"]
    S2["Stage 2: Gemini 3.5 Flash-Lite\nMEDIA_RESOLUTION_LOW · Optional Tiered Escalation"]
    RAG["2-Stage Hybrid RAG\ngemini-embedding-001 (768d) + LRU TTL Cache + Smart Rerank Skip"]
    VER["Deterministic Grounding Verifier\nADR 003 Safety Filter · Citation Check · Bounded Retry (max 2)"]

    DB["Supabase Postgres\n18 Tables · RLS · pgvector HNSW · tsvector GIN · Private Storage"]
    LF["Langfuse Cloud\nTraces · Token/Cost Usage · Human Review Scores"]

    UI --> GW --> API
    API --> S0 --> S1 --> ROI --> S2
    API <--> RAG <--> DB
    S2 --> VER --> LF
    API <--> DB
```

---

## Key Features

- **Live Mac / Browser Camera (`/live`):** Real-time 2 FPS client-side motion gating with double-buffered TypedArrays, dwell & cooldown sliders, **ROI Zone Crop** toggle, 3-frame temporal storyboards (`t-2s | t0 | t+2s`), live cost/cache telemetry, and Confirm/Dismiss feedback synced to Langfuse.
- **Interactive Zone & Tripwire Editor (`/cameras`):** Draw resolution-independent (`0..1` normalized) polygon zones and directional tripwires directly on a 16:9 canvas, validate MP4/WebM magic bytes (`ftyp`/`EBML`), and export coordinates.
- **2-Stage Hybrid Policy Search (`/policies`):** Compare local Vector / Keyword / RRF preview or run **Live Supabase Search** powered by `gemini-embedding-001` (768-dim), `match_policy_chunks_hybrid` (RRF `k=60`), prompt-injection sanitization, embedding cache hit badges, and smart reranker skipping.
- **Evidence Timeline & Review Flow (`/demo`, `/incidents`):** Scrubbable incident timeline (`E1..E4` markers), cascade efficiency funnel, citation verification badge, dismiss-reason analytics, and audit trail.
- **Reproducible Benchmarks (`/benchmarks`):** Transparent side-by-side comparison of baseline vs SentinelAI across CV cascade rules, Hybrid RAG, and VLM grounding checks.
- **Dual Theme & Clean UI:** CSS-variable Light (default) and Dark theme with zero-flash initialization, responsive sticky navigation, and Docker-free deployment.

---

## Benchmarks & Measured Results

> **Transparency Note:** Sections 1–3 report results from the deterministic **`synthetic-v1`** regression suite (`is_synthetic=true`). Sections 4–5 report **live Gemini API & local CPU measurements** captured on `2026-12-25` via `eval/run_finops_bench.py` (`is_synthetic_image=true`). Replace with labeled real CCTV clips before claiming production detection accuracy.

### 1. Live Gemini 3.5 Token, Cost & Latency (`eval/reports/finops_live_report.json`)

Measured against live Google Gemini REST API (`x-goog-api-key` header auth, `640×360` synthetic warehouse scene; pricing per 1M tokens: `flash-lite` `$0.10/$0.40`, `flash` `$0.30/$2.50`):

| Configuration | Model | Media Res | JPEG Size | Input Tok | Output Tok | Latency | Cost / Call | Valid JSON |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | :---: |
| Baseline (Full, Default) | `gemini-3.5-flash-lite` | `DEFAULT` | `8,284 B` | `1,141` | `186` | `1,692.9 ms` | `$0.000189` | Yes |
| Full + Low Res | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_LOW` | `8,284 B` | **`305`** (`-73.3%`) | `207` | `1,986.3 ms` | `$0.000113` (`-40.2%`) | Yes |
| **ROI Crop + Low Res** | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_LOW` | **`3,532 B`** (`-57.4%`) | **`307`** (`-73.1%`) | `196` | `10,790.2 ms`* | **`$0.000109`** (`-42.3%`) | Yes |
| ROI Crop + Medium Res | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_MEDIUM` | `3,532 B` | `581` (`-49.1%`) | `184` | **`1,125.5 ms`** | `$0.000132` (`-30.2%`) | Yes |
| Escalation Tier | `gemini-3.5-flash` | `MEDIA_RESOLUTION_MEDIUM` | `3,532 B` | `581` | `10` | `9,235.4 ms` | `$0.000199` | No** |

*\*Single-run cloud tail latency after transient HTTP 503 retries; prior low-res probes completed in `1,986–2,660 ms`.*  
*\*\*Caught real truncation under a `320`-token cap (`gemini-3.5-flash` spends reasoning tokens inside `maxOutputTokens`); fixed in `backend/app/vlm/gemini.py` by raising non-lite `maxOutputTokens` to `1024`.*

**Linear Cost Projection (10,000 VLM calls, excluding cache hits & motion gating):**
- Baseline (`DEFAULT`): **`$1.89` / 10k calls**
- Optimized (`MEDIA_RESOLUTION_LOW` + ROI crop): **`$1.09` / 10k calls** (**`-42.3%` cost**, **`-73.1%` input tokens**)

### 2. Local Microbenchmarks & Embedding Cache (`eval/reports/finops_live_report.json`)

| Component | Measured Result | Impact |
| --- | ---: | --- |
| Live Embedding Cold (`gemini-embedding-001`, 768-dim) | `617.2 ms` | Live REST call |
| Live Embedding Warm Cache Hit (LRU TTL) | **`0.0244 ms`** | **`$0` cost**, identical 768-dim vector |
| ROI Zone Crop (`640×360` → zone + 20% margin) | **`5.78 ms`** | **`-57.36%`** payload (`8,284 B → 3,532 B`) |
| 64-bit Perceptual `dHash` Compute | `1.646 ms` | Pillow 13 (`get_flattened_data()`) |
| SHA-256 / `dHash` Cache Lookup | `0.0005 ms` | In-memory, **`$0`** API cost |
| Prompt-Injection Guard Regex Scan | `0.0167 ms` | Flags & sanitizes injection attempts |
| Reranker Smart-Skip (`>=1.25x` RRF gap) | `score_gap_1.63x` | Skips paid Stage-2 LLM rerank |
| FastAPI `/api/v1/health` (warm avg of 5) | `4.09 ms` | `HTTP 200` |
| FastAPI `/api/v1/live/cost-stats` (warm avg of 5) | `4.05 ms` | `HTTP 200` |

### 3. Golden Regression Suite (`synthetic-v1`)

| Benchmark | Metric | Baseline | SentinelAI |
| --- | --- | ---: | ---: |
| **CV Cascade** ([cv_rules_report.json](eval/reports/cv_rules_report.json)) | Precision / Recall / F1 | `33.3% / 100.0% / 50.0%` | **`100.0% / 100.0% / 100.0%`** |
| **CV Cascade** | False Positives | `2` | **`0`** |
| **CV Cascade** | YOLO Frames Inferred / Skip % | `56 / 56` (`0.0%` skip) | **`29 / 56` (`48.21%` skip)** |
| **Hybrid RAG** ([rag_eval_report.json](eval/reports/rag_eval_report.json)) | Recall@3 / MRR / Cross-Org Leaks | `100% / 1.00 / 0` | **`100% / 1.00 / 0`** (`6` queries) |
| **Grounding Verifier** ([vlm_grounding_report.json](eval/reports/vlm_grounding_report.json)) | Unsupported Citation Leak Rate | `66.7%` | **`0.0%`** (`3` bounded retries) |

Re-run everything locally:

```bash
backend/.venv/bin/python eval/run_cv_eval.py
backend/.venv/bin/python eval/run_rag_eval.py
backend/.venv/bin/python eval/run_vlm_eval.py
backend/.venv/bin/python eval/run_finops_bench.py
```

---

## FinOps & Security Controls

| Layer | Protection | Production Setting |
| --- | --- | --- |
| **Spend Circuit-Breaker** | Hard daily USD cap (`0.0` acts as strict kill-switch) + UTC rollover | `VLM_DAILY_BUDGET_USD=0.05` |
| **Model Lock** | Server-side escalation lock prevents client-triggered expensive models | `VLM_ALLOW_ESCALATION=false` |
| **Rate Limiting** | Per-IP + global sliding-window limits on all AI endpoints | `/live`: `6/min/IP` (`12` global) · `/policies`: `10/min/IP` (`20` global) |
| **Payload Cap** | Magic-byte validation (`JPEG`/`PNG`/`MP4`/`WebM`) + strict size limit | `750 KB` snapshot cap (`HTTP 413`) |
| **Cache Hygiene** | Scoped by `zone_name + single/temporal + model` | `120s` TTL, SHA-256 + `dHash64` |
| **Schedule Gate** | Optional UTC active-hours window (`$0` during authorized open hours) | `VLM_ACTIVE_START_UTC` / `END_UTC` |
| **Database & Privacy** | 2-role RBAC (`admin`, `reviewer`), RLS `(select auth.uid())`, private Storage | Signed URLs, zero raw images in Langfuse |

> **Serverless Note:** In-memory rate limits, caches, and budget counters reset on cold starts. Pair with a provider-level billing cap in Google AI Studio / Cloud Console for public demos.

---

## Core API Endpoints (`/api/v1`)

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Runtime health, Supabase & VLM provider readiness |
| `GET` | `/api/v1/live/cost-stats` | Daily spend, cache hits (`exact` / `dHash`), escalations & Langfuse status |
| `POST` | `/api/v1/live/analyze-snapshot` | ROI crop, schedule gate, 2-tier cache, Gemini 3.5 analysis & ADR 003 safety filter |
| `POST` | `/api/v1/live/feedback` | Syncs human Confirm (`1.0`) / Dismiss (`0.0`) score to Langfuse Cloud |
| `POST` | `/api/v1/policies/hybrid-search` | 2-stage live Hybrid RAG (768-dim embed + cache → RRF RPC → smart rerank skip) |
| `CRUD` | `/api/v1/cameras`, `/videos`, `/incidents` | Cameras, zones/tripwires, magic-byte uploads, SSE job progress & review audit trail |

---

## Repository Structure

```text
Sentinel-AI/
├── frontend/                  # Next.js 15, React 19, Tailwind CSS (Light/Dark theme)
│   ├── app/                   # /, /dashboard, /live, /cameras, /incidents, /policies, /benchmarks, /demo, /settings
│   ├── components/            # AppShell, ZoneDrawer, IncidentScrubber, PipelineFunnelCard, ThemeToggle
│   └── lib/                   # API client (same-origin prod fallback) & Supabase helpers
├── backend/                   # FastAPI (Python 3.12, Docker-free)
│   ├── app/api/routes/        # health, foundation, cameras, videos, incidents, live, policies_live
│   ├── app/vlm/               # gemini.py, budget.py (dHash64 + circuit-breaker), finops.py
│   ├── app/rag/               # hybrid.py, gemini_embeddings.py (LRU TTL cache + smart reranker skip)
│   ├── app/video/             # motion_gate, detector, tracker, rules, roi_crop, evidence_builder
│   ├── app/agents/            # grounding_verifier, cyclic_workflow, prompt_guard
│   ├── app/observability/     # langfuse_client.py
│   ├── scripts/               # seed_demo_policies.py (idempotent 768-dim SOP indexer)
│   └── tests/                 # 33 pytest unit & integration tests
├── supabase/
│   ├── migrations/            # 001_foundation.sql .. 008_grants.sql (18 tables + Hybrid RRF RPC)
│   └── all_migrations.sql     # Single-paste bundle for Supabase SQL Editor
├── eval/                      # run_{cv,rag,vlm}_eval.py, run_finops_bench.py & JSON reports
├── docs/                      # architecture.md, demo_script.md, adr/001..003
└── vercel.json                # Unified Vercel Services config (Next.js + FastAPI)
```

---

## Local Development (Docker-Free)

### 1. Backend (`:8000`)
```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest -v
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (`:3000`)
```bash
cd frontend
npm install
npm run typecheck
npm run build
npm run dev
```

### 3. Supabase Database
Apply `supabase/all_migrations.sql` (or `supabase/migrations/001_foundation.sql` through `008_grants.sql`) in the Supabase SQL Editor, create a **private** Storage bucket named `incident-evidence`, and populate `backend/.env` + `frontend/.env.local` from `.env.example`.

To enable live SOP results in `/policies`, create a demo user + organization row and run:
```bash
cd backend && .venv/bin/python scripts/seed_demo_policies.py
```

---

## Deployment

### Unified Deploy on Vercel (Live — Vercel Services Beta)
Both `frontend/` (Next.js 15) and `backend/` (FastAPI Python 3.12, lightweight `requirements.txt`) ship atomically under one domain via [`vercel.json`](vercel.json) — `/api/v1/*` routes directly to FastAPI with zero CORS configuration and zero Docker.

- Leave `NEXT_PUBLIC_API_BASE_URL` unset on Vercel so the frontend uses same-origin `/api/v1/*`.
- Set `VLM_DAILY_BUDGET_USD=0.05` and `VLM_ALLOW_ESCALATION=false` on public production deploys.
- For heavy offline MP4 / FFmpeg / ONNX YOLO11n processing, deploy `backend/` natively on Render/Railway using [`backend/Procfile`](backend/Procfile).

---

## Architecture Decision Records

- [ADR 001 — 3-Stage Motion-Gated Cascade Pipeline](docs/adr/001-cascade-pipeline.md)
- [ADR 002 — Zero-Extra-Infra Hybrid Search RAG (`pgvector` + `tsvector` + RRF)](docs/adr/002-hybrid-rag.md)
- [ADR 003 — Privacy-First Scope (No Facial Recognition or Intent Inference)](docs/adr/003-privacy-no-facial-rec.md)
