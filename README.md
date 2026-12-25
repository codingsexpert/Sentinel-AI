# SentinelAI

**Evidence-First Video Intelligence & Incident Triage Platform**

SentinelAI turns CCTV/uploaded video clips into **verified, policy-grounded, evidence-backed incidents** for human review — prioritizing precision, compute/cost efficiency, explainability, and privacy over noisy raw alerts.

> **Responsible Scope:** SentinelAI is a decision-support triage system. It contains **no payment/billing features** and **no facial recognition, identity matching, emotion detection, or intent inference**.

---

## Architecture

```mermaid
flowchart TD
    UI["Next.js 15 Operations Dashboard\n(Vercel · Zone Drawer · Scrubber · Cost Funnel)"]
    API["FastAPI Backend (/api/v1)\n(Python/Uvicorn · JWT Auth · RBAC · SSE · Magic-Byte Validation)"]
    DB["Supabase\n(Postgres + RLS + pgvector HNSW + tsvector GIN + Private Storage)"]

    S0["Stage 0: OpenCV Motion Gate\nSkips static frames before neural inference"]
    S1["Stage 1: ONNX YOLO11n + ByteTrack\nFootpoint Polygon · Tripwire · Dwell · Cooldown"]
    EV["Evidence Builder (FFmpeg + Optional Blur)\nPre/Post Clip · Storyboard E1..E4"]
    S2["Stage 2: Cyclic Grounding Workflow\nHybrid RRF RAG + VLM + Deterministic Verifier"]
    HR["Human Review Queue\nConfirm / Dismiss (+ FP Reason) + Audit Trail"]

    UI -->|HTTPS + JWT + SSE| API
    API <--> DB
    API --> S0 --> S1 --> EV --> S2 --> HR
    S2 -.->|Retry max 2 if ungrounded| S2
    HR --> DB
```

---

## Core Engineering Highlights

1. **3-Stage Motion-Gated Cascade:** OpenCV motion gate skips static frames → CPU-friendly ONNX YOLO11n + ByteTrack assigns temporary clip-local `track_id` → 1 timestamped storyboard VLM call per deduplicated incident.
2. **Production CV Rule Engine:** Footpoint (`bottom-center`) polygon checks (avoids foreground head-overlap false positives), directional virtual tripwires, UTC overnight schedules, hysteresis, dwell-time, and cooldown deduplication (`dedupe_key`).
3. **Hybrid Search RAG (Zero Extra Infra):** Supabase Postgres RPC `match_policy_chunks_hybrid` combining `pgvector` (HNSW) + generated `tsvector` (GIN) via **Reciprocal Rank Fusion (RRF)**, strictly isolated by `organization_id` and active policy version.
4. **Cyclic Grounding Verifier:** Bounded retry workflow (`max_retries=2`) with deterministic Python checks confirming every cited `evidence_id`, `timestamp_offset_ms`, and `policy_id` exists in retrieved records and blocking prohibited identity/intent phrasing.
5. **Security & Multi-Tenancy:** 2-role RBAC (`admin`, `reviewer`), PostgreSQL RLS using `(select auth.uid())` + private schema helpers, magic-byte upload checks (`ftyp`/`EBML`), rate limiting, `Idempotency-Key` job dedupe, and short-lived signed evidence URLs.

---

## Reproducible Benchmarks (`eval/`)

> **Transparency Note:** Sections 1–3 below are measured on the deterministic **`synthetic-v1`** regression suite (`is_synthetic=true`). Sections 4–5 are **live API & local CPU measurements** recorded on `2026-12-25` via `eval/run_finops_bench.py` (`is_synthetic_image=true`). Replace with labeled real CCTV clips before citing production accuracy.

```bash
backend/.venv/bin/python eval/run_cv_eval.py
backend/.venv/bin/python eval/run_rag_eval.py
backend/.venv/bin/python eval/run_vlm_eval.py
backend/.venv/bin/python eval/run_finops_bench.py
```

### 1. CV Cascade & Rule Accuracy (`cv_rules_report.json`)

| Config | Precision | Recall | F1 | FP | YOLO Frames | Motion Skip % |
|---|---:|---:|---:|---:|---:|---:|
| `baseline_center_no_gate_no_dwell` | 33.3% | 100.0% | 50.0% | 2 | 56 / 56 | 0.0% |
| `sentinelai_cascade_footpoint_dwell_cooldown` | **100.0%** | **100.0%** | **100.0%** | **0** | **29 / 56** | **48.21%** |

### 2. Hybrid RAG (`rag_eval_report.json`)

| Mode | Queries | Recall@3 | MRR | Cross-Org Leaks |
|---|---:|---:|---:|---:|
| `vector` | 6 | 100.0% | 1.00 | 0 |
| `fts` | 6 | 100.0% | 1.00 | 0 |
| `hybrid` | 6 | 100.0% | 1.00 | **0** |

### 3. VLM Grounding Verifier (`vlm_grounding_report.json`)

| Metric | Baseline (Single-Pass) | SentinelAI (Cyclic Verifier) |
|---|---:|---:|
| Unsupported Citation Leak Rate | 66.7% | **0.0%** |
| Verified Grounded Rate | 33.3% | **66.7%** |
| Retries Triggered | 0 | 3 |

### 4. Live Gemini 3.5 Token, Cost & Latency (`finops_live_report.json`)

Measured against live Google Gemini API (`640×360` synthetic warehouse scene, single-run latency includes transient cloud jitter; rates: `flash-lite` `$0.10/$0.40` per 1M tokens, `flash` `$0.30/$2.50` per 1M tokens):

| Configuration | Model | Media Res | JPEG Size | Input Tok | Output Tok | Latency | Est. Cost / Call | Valid JSON |
|---|---|---|---:|---:|---:|---:|---:|:---:|
| Baseline (Full, Default) | `gemini-3.5-flash-lite` | `DEFAULT` | `8,284 B` | `1,141` | `186` | `1,692.9 ms` | `$0.000189` | Yes |
| Full + Low Res | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_LOW` | `8,284 B` | **`305`** (`-73.3%`) | `207` | `1,986.3 ms` | `$0.000113` (`-40.2%`) | Yes |
| **ROI Crop + Low Res** | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_LOW` | **`3,532 B`** (`-57.4%`) | **`307`** (`-73.1%`) | `196` | `10,790.2 ms`* | **`$0.000109`** (`-42.3%`) | Yes |
| ROI Crop + Medium Res | `gemini-3.5-flash-lite` | `MEDIA_RESOLUTION_MEDIUM` | `3,532 B` | `581` (`-49.1%`) | `184` | **`1,125.5 ms`** | `$0.000132` (`-30.2%`) | Yes |
| Escalation Tier | `gemini-3.5-flash` | `MEDIA_RESOLUTION_MEDIUM` | `3,532 B` | `581` | `10` | `9,235.4 ms` | `$0.000199` | No** |

*\*Single-run cloud tail spike after transient HTTP 503 retries; prior low-res probes completed in `1,986–2,660 ms`.*  
*\*\*Live benchmark caught `gemini-3.5-flash` returning truncated JSON (`10` output tokens) under a `320`-token cap — useful finding before enabling heavy escalation.*

**Linear Cost Projection (10,000 VLM calls, excluding cache hits & motion gating):**
- Baseline (`DEFAULT`): **`$1.89` / 10k calls**
- Optimized (`MEDIA_RESOLUTION_LOW` + ROI crop): **`$1.09` / 10k calls** (**`-42.3%`**, **`-73.1%` input tokens**)

### 5. Local Microbenchmarks & Embedding Cache (`finops_live_report.json`)

| Component | Measured Result | Notes |
|---|---:|---|
| Live Embedding Cold (`gemini-embedding-001`, 768-dim) | `617.2 ms` | Live REST call (`x-goog-api-key`) |
| Live Embedding Warm Cache Hit (LRU TTL) | **`0.0244 ms`** | **`$0` cost**, identical 768-dim vector |
| ROI Zone Crop (`640×360` → zone + 20% margin) | **`5.78 ms`** | Payload `8,284 B → 3,532 B` (**`-57.36%`**) |
| 64-bit Perceptual `dHash` Compute | `1.646 ms` | Pillow 13 `get_flattened_data()` |
| SHA-256 / `dHash` Cache Lookup | `0.0005 ms` | In-memory, `$0` API spend |
| Prompt-Injection Guard Regex Scan | `0.0167 ms` | Blocked sample injection query |
| Reranker Smart-Skip | `score_gap_1.63x` | Skips paid Stage-2 LLM rerank when decisive |
| FastAPI `GET /api/v1/health` (local avg of 5) | `4.09 ms` | `HTTP 200` |
| FastAPI `GET /api/v1/live/cost-stats` (local avg of 5) | `4.05 ms` | `HTTP 200` |

### Resume-Ready Metric Highlights

> Always keep dataset scope explicit (`synthetic-v1` vs live Gemini API) when citing in resumes or interviews.

- Reduced VLM **input tokens by `73.1%`** (`1,141 → 307`) and **per-call cost by `42.3%`** (`$0.000189 → $0.000109`; `$1.89 → $1.09` per 10k calls) on live `gemini-3.5-flash-lite` using `MEDIA_RESOLUTION_LOW` + ROI zone cropping (`-57.4%` JPEG bytes in `5.78 ms`).
- Cut **embedding lookup latency from `617.2 ms` to `0.0244 ms`** (`$0` API cost) via bounded LRU TTL caching on 768-dim `gemini-embedding-001` vectors, plus smart-skipping Stage-2 reranking on `>=1.25x` RRF score gaps.
- On the deterministic `synthetic-v1` CV suite, **improved rule F1 from `50.0%` to `100.0%`** (false positives `2 → 0`) while **skipping `48.21%` of frames** (`56 → 29` inferred) via motion gating + footpoint polygons + dwell/cooldown deduplication.
- On the deterministic `synthetic-v1` grounding suite, **reduced unsupported citation leaks from `66.7%` to `0.0%`** with a bounded cyclic verifier (`max_retries=2`), while keeping Hybrid RAG cross-org leakage at **`0`** (`Recall@3 = 100%`, `MRR = 1.00`).

---

## Build Roadmap (All Core Phases Implemented)

- [x] **Phase 0:** Repo audit, architecture docs, ADRs, env templates
- [x] **Phase 1:** Foundation — FastAPI, Next.js 15, Supabase Auth & 2-org RLS
- [x] **Phase 2:** Cameras, magic-byte upload validation, SSE job tracking & interactive Zone/Tripwire Drawer
- [x] **Phase 3:** 3-Stage CV pipeline (Motion Gate, ONNX YOLO + ByteTrack, Rules, Evidence Builder)
- [x] **Phase 4:** Operations dashboard, timeline scrubber, cost funnel card, review flow & `/demo` mode
- [x] **Phase 5:** Hybrid RAG (`pgvector` + `tsvector` + RRF) & replaceable VLM adapter
- [x] **Phase 6:** Cyclic grounding workflow & deterministic verifier
- [x] **Phase 7:** Reproducible `eval/` benchmark suite & `/benchmarks` page
- [x] **Phase 8:** Docker-free deployment config (`Procfile`, `requirements.txt`), demo script & portfolio documentation

*Stretch goals (optional after live keys are connected): live RTSP worker, Redis + Celery distributed queue, Langfuse tracing.*

---

## Local Development (Docker-Free)

### Backend
```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -v
.venv/bin/ruff check .
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run typecheck
npm run build
npm run dev
```

### Database (Supabase)
Apply SQL migrations sequentially from `supabase/migrations/001_foundation.sql` through `008_grants.sql` (or paste `supabase/all_migrations.sql`), create a **private** storage bucket named `incident-evidence`, and populate `frontend/.env.local` + `backend/.env` using `.env.example`.

---

## Split Deployment Plan

- **Frontend (`frontend/`):** Deploy to **Vercel** (`NEXT_PUBLIC_API_BASE_URL` → backend URL).
- **Backend + CV Worker (`backend/Procfile` + `backend/requirements.txt`):** Deploy natively using Python buildpacks on **Render**, **Railway**, or **Koyeb** — zero Docker required (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **Data / Auth / Storage / Vector:** Hosted **Supabase**.

See [docs/demo_script.md](docs/demo_script.md) for the 60–90s walkthrough guide and [docs/adr/](docs/adr/) for Architecture Decision Records.
