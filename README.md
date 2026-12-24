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

> **Transparency Note:** Tables below are measured directly by running the CLI commands on the deterministic **`synthetic-v1`** regression suite (`is_synthetic=true`). Replace with labeled real CCTV clips and neural embeddings before citing production accuracy.

```bash
python eval/run_cv_eval.py
python eval/run_rag_eval.py
python eval/run_vlm_eval.py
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
Apply SQL migrations sequentially from `supabase/migrations/001_foundation.sql` through `007_eval_runs.sql`, create a **private** storage bucket named `incident-evidence`, and populate `frontend/.env.local` + `backend/.env` using `.env.example`.

---

## Split Deployment Plan

- **Frontend (`frontend/`):** Deploy to **Vercel** (`NEXT_PUBLIC_API_BASE_URL` → backend URL).
- **Backend + CV Worker (`backend/Procfile` + `backend/requirements.txt`):** Deploy natively using Python buildpacks on **Render**, **Railway**, or **Koyeb** — zero Docker required (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- **Data / Auth / Storage / Vector:** Hosted **Supabase**.

See [docs/demo_script.md](docs/demo_script.md) for the 60–90s walkthrough guide and [docs/adr/](docs/adr/) for Architecture Decision Records.
