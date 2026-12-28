<div align="center">

# SentinelAI

**Evidence-First Video Intelligence & Incident Triage Platform**

Turns camera feeds and video clips into verified, policy-grounded incidents for human review — engineered for precision, low latency, and strict API cost control.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-AWS%20EC2-FF9900?style=flat-square&logo=amazonaws&logoColor=white)](https://sentinelai-mukesh.duckdns.org)
[![CI & Eval Gate](https://github.com/codingsexpert/Sentinel-AI/actions/workflows/ci-eval-gate.yml/badge.svg)](https://github.com/codingsexpert/Sentinel-AI/actions/workflows/ci-eval-gate.yml)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?style=flat-square&logo=nextdotjs)](https://nextjs.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python%203.12-009688?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector-3FCF8E?style=flat-square&logo=supabase)](https://supabase.com)
[![Gemini 3.5](https://img.shields.io/badge/Gemini-3.5%20Flash--Lite-4285F4?style=flat-square&logo=google)](https://ai.google.dev)
[![License](https://img.shields.io/badge/License-All%20Rights%20Reserved-334155?style=flat-square)](LICENSE)

**[Live App](https://sentinelai-mukesh.duckdns.org)** · **[Architecture](docs/architecture.md)** · **[AWS Deploy](deploy/aws/README.md)** · **[ADRs](docs/adr/)**

</div>

---

> **Responsible AI Scope:** Human-in-the-loop decision support only. No facial recognition, identity matching, emotion/intent inference, or billing code.

## Measured Metrics

| Metric | Current Value | Notes |
| :--- | :--- | :--- |
| **VLM Usage** | **`307` input tok · `$0.000109`/call** | Live `gemini-3.5-flash-lite` (`MEDIA_RESOLUTION_LOW` + ROI crop)* |
| **ROI Zone Crop** | **`3,532 B` JPEG · `5.8 ms`** | `640×360` cropped to zone + 20% margin |
| **Embedding Lookup** | **`0.024 ms` warm (`617 ms` cold)** | 768-dim `gemini-embedding-001` with LRU TTL cache (`$0`) |
| **Frame / Cache Gate** | **`48.2%` motion skip · `0.0005 ms` hit** | `synthetic-v1` CV suite · SHA-256 + `dHash64` lookup |
| **Rule & RAG Quality** | **`100%` F1 · `0` FP · `0` org leaks** | `synthetic-v1` (`100%` Recall@3, `1.00` MRR, `0.0%` citation leaks) |

<sup><i>*Projected linear rate: <code>$1.09</code> / 10k uncached calls (excludes motion gating and cache hits). Full reports live in <a href="eval/reports/">eval/reports/</a>; replace synthetic suites with labeled CCTV footage before citing production detection accuracy.</i></sup>

---

## How It Works

```mermaid
flowchart LR
    UI["Next.js 15\n(Live · Zones · Demo)"] --> API["FastAPI (/api/v1)\nRate Limits · Budget Guard"]
    API --> S0["Motion Gate → ROI Crop\nSHA-256 + dHash64 Cache"] --> VLM["Gemini 3.5 Flash-Lite\nMEDIA_RESOLUTION_LOW"] --> VER["Grounding Verifier\nSafety Filter"]
    API <--> RAG["Hybrid RAG (768d)\nLRU Cache · Rerank Skip"] <--> DB[("Supabase\nRLS · pgvector")]
    VER --> LF["Langfuse Traces\n& Feedback"]
```

- **Cost-First Cascade:** Browser/OpenCV motion gating skips static frames, ROI cropping outputs compact **`3,532 B` JPEGs (`5.8 ms`)**, and low-res Gemini + 2-tier caching keeps spend bounded (`$0.05/day` prod cap, `$0.00` kill-switch).
- **Evidence-First Triage:** Footpoint (`bottom-center`) polygon rules, dwell timers, and cooldown dedupe produce timestamped snapshots instead of noisy alerts.
- **Grounded & Safe:** Supabase Hybrid Search (`pgvector` HNSW + `tsvector` GIN + RRF), prompt-injection guard, per-IP rate limits, and deterministic citation checks ensure zero ungrounded claims.

---

## What's Inside

- **`/live`** — Browser/Mac camera with 2 FPS motion gate, **ROI Crop** toggle, 3-frame storyboard, live spend telemetry, and Langfuse feedback.
- **`/cameras`** — Normalized (`0..1`) polygon/tripwire canvas editor and MP4/WebM magic-byte validation.
- **`/policies`** — Hybrid policy search (instant preview + live Supabase 768-dim RRF with cache & rerank-skip badges).
- **`/demo` & `/incidents`** — Scrubbable timeline (`E1..E4`), efficiency funnel, and human Confirm/Dismiss workflow.
- **`/benchmarks` & `/settings`** — Side-by-side eval reports, RBAC rules, Light/Dark theme, and active cost policies.

---

## Quick Start (Docker-Free)

```bash
# 1. Backend (:8000)
cd backend && uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/ruff check . && .venv/bin/pytest -q          # 38 passed
.venv/bin/uvicorn app.main:app --reload --port 8000

# 2. Frontend (:3000)
cd frontend && npm install && npm run typecheck && npm run dev
```

Apply [`supabase/all_migrations.sql`](supabase/all_migrations.sql) in Supabase, create a private `incident-evidence` bucket, and copy `.env.example` → `backend/.env` & `frontend/.env.local`.

Re-run benchmarks:

```bash
backend/.venv/bin/python eval/run_cv_eval.py
backend/.venv/bin/python eval/run_rag_eval.py
backend/.venv/bin/python eval/run_vlm_eval.py
backend/.venv/bin/python eval/run_finops_bench.py
```

---

## Deployment & Docs

Live app runs **Next.js 15 + FastAPI** on **AWS EC2 (Amazon Linux 2023, `t3.micro`)** using hardened **`systemd`** services and a **Caddy** reverse proxy with automated Let's Encrypt HTTPS (same-origin `/api/v1/*`, zero CORS, zero Docker).

- **[AWS EC2 Deployment Guide](deploy/aws/README.md)** — `setup-ec2.sh`, `deploy.sh`, `Caddyfile`, `systemd` units & GitHub Actions CD
- **[Architecture, API & FinOps Details](docs/architecture.md)** — Full endpoint table, guardrails, microbenchmarks, and deployment topology
- **[ADRs](docs/adr/)** — [Cascade Pipeline](docs/adr/001-cascade-pipeline.md) · [Hybrid RAG](docs/adr/002-hybrid-rag.md) · [Privacy Scope](docs/adr/003-privacy-no-facial-rec.md)
- **[Security Policy](SECURITY.md)** · **[Feedback & Contributing](CONTRIBUTING.md)**

---

## License

**© 2026 Mukesh Singh (`@codingsexpert`) — All Rights Reserved.**

This repository is published strictly for **portfolio review and evaluation**. Copying, redistributing, re-hosting, modifying, or using this code commercially or in other projects without written permission is not permitted. See [`LICENSE`](LICENSE) for full terms.
