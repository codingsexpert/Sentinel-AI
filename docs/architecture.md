# SentinelAI Architecture

SentinelAI converts uploaded or demo video feeds into verified, policy-grounded, evidence-backed incidents via a **3-Stage Motion-Gated Cascade** and a **Cyclic Grounding-Checked Investigation Graph**.

## High-Level Flow

```mermaid
flowchart TD
    UI["Next.js Operations Dashboard\n(Demo | Zone Drawer | Scrubber | Cost Funnel)"]
    API["FastAPI Backend (/api/v1)\n(JWT Auth | RBAC | Upload Validation | SSE)"]
    DB["Supabase\n(Postgres + RLS + pgvector + GIN + Private Storage)"]

    S0["Stage 0: OpenCV Motion Gate\nSkip static frames, keep timestamps"]
    S1["Stage 1: ONNX YOLO11n + ByteTrack\nFootpoint Polygon + Tripwire + Dwell/Cooldown"]
    EV["Evidence Builder (FFmpeg + Optional Blur)\nPre/Post Clip + Labeled Storyboard (E1..E6)"]
    S2["Stage 2: Cyclic LangGraph\nHybrid RRF RAG + VLM + Deterministic Verifier"]
    HR["Human Review Queue\nConfirm / Dismiss (+ FP Reason) + Audit Log"]

    UI -->|HTTPS + JWT| API
    API -->|SSE Live Stage| UI
    API <--> DB
    API --> S0 --> S1 --> EV --> S2 --> HR
    S2 -.->|Retry max 2 if ungrounded| S2
    HR --> DB
```

## Key Design Decisions

- **2-Role Multi-Tenant Model:** `admin` and `reviewer` roles scoped to `organizations` with PostgreSQL Row Level Security (RLS) verified across 2 separate organizations.
- **Cascade Telemetry:** Every `video_asset` and `incident` tracks `total_sampled_frames`, `motion_passed_frames`, `cv_inferred_frames`, `candidate_events_raw`, `incidents_after_dedupe`, `vlm_calls`, `estimated_cost_usd`, and `processing_duration_ms`.
- **Hybrid RAG:** `pgvector` HNSW + Postgres `tsvector` GIN combined via Reciprocal Rank Fusion (RRF), strictly isolated by `organization_id`.
- **Deterministic Grounding Gate:** LangGraph checks every cited `evidence_id`, `timestamp_offset_ms`, and `policy_id` against database records before saving an investigation report.
- **Unified Deployment (Docker-Free):** Frontend (`frontend/`, Next.js 15) and lightweight FastAPI API (`backend/`) deploy atomically on **Vercel Services (Beta)** via `vercel.json` (same-origin `/api/v1/*`, zero CORS). For heavy offline MP4 / FFmpeg / ONNX YOLO11n jobs, deploy `backend/` natively on Render/Railway using `backend/Procfile` + `backend/requirements.txt`. Data layer runs on hosted Supabase.

See [docs/adr/](adr/) for detailed Architecture Decision Records.
