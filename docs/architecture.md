# SentinelAI Architecture & Reference

SentinelAI converts live camera feeds and uploaded video clips into verified, policy-grounded, evidence-backed incidents via a **3-Stage Motion-Gated Cascade** and a **Cyclic Grounding-Checked Investigation Workflow**.

## High-Level Flow

```mermaid
flowchart TD
    UI["Next.js 15 Dashboard\n(Light/Dark · Live · Zone Drawer · Scrubber · Benchmarks)"]
    GW["Caddy TLS Edge on AWS EC2 (Same-Origin, Zero CORS)"]
    API["FastAPI Backend (/api/v1)\nRate Limits · Budget Guard · RBAC · Magic-Byte Check · GZip"]
    DB["Supabase\n(Postgres + RLS + pgvector HNSW + tsvector GIN + Private Storage)"]
    LF["Langfuse Cloud\n(Traces · Cost · Human Review Scores)"]

    S0["Stage 0: Motion Gate\nSkip static frames, keep timestamps"]
    S1["Stage 1: ONNX YOLO11n + ByteTrack\nFootpoint Polygon + Tripwire + Dwell/Cooldown"]
    ROI["FinOps Pre-Processor\nROI Zone Crop (+20% margin) · SHA-256 + dHash64 Cache"]
    S2["Stage 2: Gemini 3.5 Flash-Lite\nMEDIA_RESOLUTION_LOW · Optional Escalation"]
    RAG["2-Stage Hybrid RAG\ngemini-embedding-001 (768d) + LRU Cache + Smart Rerank Skip"]
    VER["Deterministic Grounding Verifier\nADR 003 Safety Filter · Citation Check · Bounded Retry (max 2)"]

    UI --> GW --> API
    API --> S0 --> S1 --> ROI --> S2 --> VER --> LF
    API <--> RAG <--> DB
    API <--> DB
```

---

## Core API Endpoints (`/api/v1`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service health, environment, Supabase & VLM readiness |
| `GET` | `/api/v1/live/cost-stats` | Daily spend, exact/`dHash` cache hits, escalations & Langfuse status |
| `POST` | `/api/v1/live/analyze-snapshot` | ROI crop, schedule gate, 2-tier cache, Gemini analysis & safety filter |
| `POST` | `/api/v1/live/feedback` | Syncs human Confirm (`1.0`) / Dismiss (`0.0`) scores to Langfuse |
| `POST` | `/api/v1/policies/hybrid-search` | 768-dim embedding + LRU cache → Supabase RRF RPC → smart rerank skip |
| `CRUD` | `/api/v1/cameras`, `/videos`, `/incidents` | Cameras, zones/tripwires, uploads, SSE job progress & review audit trail |

---

## FinOps & Security Guardrails

| Control | Implementation | Production Default |
| :--- | :--- | :--- |
| **Spend Circuit-Breaker** | Hard daily USD cap with UTC rollover (`0.0` = emergency kill-switch) | `VLM_DAILY_BUDGET_USD=0.05` |
| **Model Escalation Lock** | Server-side override keeps public traffic on `flash-lite` | `VLM_ALLOW_ESCALATION=false` |
| **Rate Limiting** | Per-IP + global sliding-window limits on AI routes | `/live`: `6/min/IP` (`12` global) · `/policies`: `10/min/IP` (`20` global) |
| **Payload Validation** | Magic-byte checks (`JPEG`/`PNG`/`MP4`/`WebM`) + size caps | `750 KB` snapshot cap (`HTTP 413`) |
| **Cache Key Isolation** | Scoped by `zone_name \| single/temporal \| model` | `120s` TTL (`SHA-256` + `dHash64`) |
| **Schedule Gate** | Optional UTC monitoring window (`$0` during open hours) | `VLM_ACTIVE_START_UTC` / `END_UTC` |
| **Multi-Tenancy & Privacy** | 2-role RBAC (`admin`, `reviewer`), RLS `(select auth.uid())`, private Storage | Signed URLs · no raw images in Langfuse |

> **Single-Worker Note:** On AWS EC2 (`t3.micro`), FastAPI runs with `--workers 1` so in-memory rate limits, `dHash64` caches, LRU embedding caches, and daily budget counters stay warm and unified in one process. Pair with a provider-level billing cap in Google AI Studio for public demos.

---

## Detailed Benchmarks (`eval/reports/finops_live_report.json`)

Measured `2026-12-25` on a synthetic `640×360` warehouse scene (`gemini-3.5-flash-lite`, `x-goog-api-key` header auth; rates `$0.10/$0.40` per 1M tokens for `flash-lite`, `$0.30/$2.50` for `flash`):

| Configuration | JPEG Size | Input Tok | Output Tok | Latency | Cost / Call | Valid JSON |
| :--- | ---: | ---: | ---: | ---: | ---: | :---: |
| Baseline (`DEFAULT` res) | `8,284 B` | `1,141` | `186` | `1,692.9 ms` | `$0.000189` | Yes |
| Full + `MEDIA_RESOLUTION_LOW` | `8,284 B` | `305` | `207` | `1,986.3 ms` | `$0.000113` | Yes |
| **ROI Crop + `MEDIA_RESOLUTION_LOW`** | **`3,532 B`** | **`307`** | `196` | `10,790.2 ms`* | **`$0.000109`** | Yes |
| ROI Crop + `MEDIA_RESOLUTION_MEDIUM` | `3,532 B` | `581` | `184` | `1,125.5 ms` | `$0.000132` | Yes |
| `gemini-3.5-flash` (`MEDIUM`) | `3,532 B` | `581` | `10` | `9,235.4 ms` | `$0.000199` | No** |

*\*Single-run cloud tail latency after transient HTTP 503 retries; prior low-res probes completed in `1,986–2,660 ms`.*  
*\*\*Caught truncation under a `320`-token cap (`gemini-3.5-flash` uses reasoning tokens inside `maxOutputTokens`). Fixed in `backend/app/vlm/gemini.py` by raising non-lite `maxOutputTokens` to `1024`.*

**Local CPU & API Microbenchmarks:**
- Live `gemini-embedding-001` (768-dim): `617.2 ms` cold → **`0.0244 ms`** warm cache hit (`$0`)
- ROI zone crop (`640×360` → zone + 20% margin): **`5.78 ms`** (`-57.36%` bytes)
- 64-bit perceptual `dHash`: `1.646 ms` · Cache lookup: `0.0005 ms` · Prompt guard scan: `0.0167 ms`
- Reranker smart-skip (`>=1.25x` RRF gap): `1.63x` gap skipped paid Stage-2 rerank
- FastAPI `/api/v1/health`: `4.09 ms` · `/api/v1/live/cost-stats`: `4.05 ms` (warm avg of 5)

---

## Deployment

- **Unified Deployment (AWS EC2, Zero Docker):** Frontend (`frontend/`, Next.js 15) and FastAPI API (`backend/`) run on **AWS EC2 (Amazon Linux 2023, `t3.micro`)** managed by hardened `systemd` services behind a **Caddy** reverse proxy with automated Let's Encrypt TLS (`/*` → `127.0.0.1:3000`, `/api/v1/*` → `127.0.0.1:8000`, same-origin, zero CORS). Leave `NEXT_PUBLIC_API_BASE_URL` empty in `frontend/.env.local`. See [`deploy/aws/README.md`](../deploy/aws/README.md).
- **Heavy CV Worker (Optional):** For offline MP4 / FFmpeg / ONNX YOLO11n jobs, run `backend/scripts/run_cv_worker.py` on a dedicated worker or GPU instance (`backend/infra/modal_yolo_worker.py`).
- **Database:** Hosted Supabase (`supabase/all_migrations.sql`, 18 tables + private `incident-evidence` bucket).
- **Live SOP Seeding:** After creating a demo user + organization row, run `cd backend && .venv/bin/python scripts/seed_demo_policies.py`.

See [docs/adr/](adr/) for Architecture Decision Records.
